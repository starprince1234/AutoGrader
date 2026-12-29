#!/usr/bin/env bash
set -euo pipefail
umask 077
fail() { printf '[autograder-deploy] ERROR: %s\n' "$*" >&2; exit 1; }
sha="${1:-}"
stage="${2:-}"
[[ "$sha" =~ ^[a-f0-9]{40}$ ]] || fail "a full Git commit SHA is required"
root=/opt/autograder
stage_id="${stage##*/}"
[[ "$stage" == "$root/staging/$stage_id" && "$stage_id" =~ ^${sha}-[1-9][0-9]*-[1-9][0-9]*$ ]] || fail "invalid staging path"
release="$root/releases/$stage_id"
[[ -d "$stage/MAIN" && ! -L "$stage" && ! -e "$release" ]] || fail "invalid candidate release"

# Build before interrupting the running API. A failed candidate is kept for diagnosis.
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
export NO_PROXY=localhost,127.0.0.1,::1 no_proxy=localhost,127.0.0.1,::1
install -d -m 0755 "$root/releases"
# nsjail 的 default / workspace_prep profile 把工作区 bind 到沙箱内 `/workspace`，而沙箱根是宿主
# `/` 的只读 bind：服务账号在用户命名空间里无法在只读根上创建挂载点，因此宿主 `/workspace`
# 必须预先存在（空目录即可；沙箱内会被本次运行的工作区覆盖）。
install -d -m 0755 /workspace
mv "$stage" "$release"
chown -R autograder:autograder "$release"
if ! runuser -u autograder -- env HOME=/var/lib/autograder \
    UV_PROJECT_ENVIRONMENT="$release/MAIN/.venv" \
    UV_PYTHON_INSTALL_DIR="$root/python" UV_CACHE_DIR=/var/cache/autograder/uv \
    /usr/local/bin/uv sync --offline --project "$release/MAIN" --extra modules --no-dev --locked; then
    printf '[autograder-deploy] offline uv sync missed cache; falling back to online sync\n' >&2
    if timeout 10 curl --silent --output /dev/null --fail \
        --proxy http://127.0.0.1:7893 https://pypi.org/ 2>/dev/null; then
        export HTTP_PROXY=http://127.0.0.1:7893 HTTPS_PROXY=http://127.0.0.1:7893
        export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"
    else
        printf '[autograder-deploy] local proxy 127.0.0.1:7893 unavailable; using direct egress for uv sync\n' >&2
        unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
    fi
    runuser -u autograder -- env HOME=/var/lib/autograder \
        UV_PROJECT_ENVIRONMENT="$release/MAIN/.venv" \
        UV_PYTHON_INSTALL_DIR="$root/python" UV_CACHE_DIR=/var/cache/autograder/uv \
        /usr/local/bin/uv sync --project "$release/MAIN" --extra modules --no-dev --locked
    unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy
fi
python="$release/MAIN/.venv/bin/python"
runuser -u autograder -- "$python" --version

set -a
source /etc/autograder/setup.env
source /etc/autograder/runtime.env
set +a
export B4_MODULE_ROOT="$release"

# Import the exact release and assemble its routers before interrupting the API.
runuser --preserve-environment --user autograder -- \
    env HOME=/var/lib/autograder USER=autograder LOGNAME=autograder B4_MODULE_ROOT="$release" \
    "$python" -c 'from autograder_host.main import app; print("candidate application assembled:", app.title)'

# A fresh host has no installed units yet; "stop the previous release" must be a no-op there
# instead of aborting the deployment (systemctl stop fails for unknown units).
for unit in autograder-worker.service autograder-b3-consumer.service autograder.service; do
    if systemctl cat "$unit" >/dev/null 2>&1; then
        systemctl stop "$unit"
    fi
done
runuser --preserve-environment --user autograder -- \
    env HOME=/var/lib/autograder USER=autograder LOGNAME=autograder \
    bash "$release/MAIN/scripts/production-prepare.sh"

# Published application files are readable but not writable by the API service.
chown -R root:autograder "$release"
chmod -R g+rX,o-rwx "$release"
chmod 0755 "$release"
install -m 0644 "$release/MAIN/deploy/autograder.service" /etc/systemd/system/autograder.service
install -m 0644 "$release/MAIN/deploy/autograder-worker.service" /etc/systemd/system/autograder-worker.service
install -m 0644 "$release/MAIN/deploy/autograder-b3-consumer.service" /etc/systemd/system/autograder-b3-consumer.service
install -m 0644 "$release/MAIN/deploy/cloudflared.service" /etc/systemd/system/cloudflared.service
install -m 0644 "$release/MAIN/deploy/autograder-intake.service" /etc/systemd/system/autograder-intake.service
install -m 0644 "$release/MAIN/deploy/autograder-intake.timer" /etc/systemd/system/autograder-intake.timer
install -m 0644 "$release/MAIN/deploy/autograder-notifications.service" /etc/systemd/system/autograder-notifications.service
install -m 0644 "$release/MAIN/deploy/autograder-notifications.timer" /etc/systemd/system/autograder-notifications.timer
systemctl daemon-reload
ln -sfn "$release" "$root/current.next"
mv -Tf "$root/current.next" "$root/current"
systemctl enable autograder.service
# 邮件收信由定时器驱动（见 autograder-intake.service 的说明）。
systemctl enable --now autograder-intake.timer
# 作业通知发送器同样由定时器驱动；先同步跑一趟，证明当前 release 能装配它
# （没有待发行时是一次成功且无副作用的行为）。
systemctl enable --now autograder-notifications.timer
runuser --preserve-environment --user autograder -- \
    "$release/MAIN/.venv/bin/python" -m autograder_b4.ops.notifications --limit 1 \
    || fail "assignment notification sender failed on this release"

# 事件流是部署基础设施（RQ-B-4-20）：没有它 B2 的 outbox 会先失败、重试耗尽后进 DLQ，
# 再让下一次部署的 B2 readiness 失败。幂等地确保它存在；已存在的流不被改写。
runuser --preserve-environment --user autograder -- \
    "$python" "$release/MAIN/deploy/ensure-nats-stream.py" \
    || fail "NATS event stream could not be ensured"
systemctl restart autograder.service

wait_ready() {
    local url="$1" attempts="$2" attempt
    for ((attempt=1; attempt<=attempts; attempt++)); do
        if curl --fail --silent --show-error --connect-timeout 5 --max-time 10 "$url" \
            | "$python" "$release/MAIN/deploy/check-readiness.py"; then
            return 0
        fi
        sleep 2
    done
    return 1
}
wait_ready http://127.0.0.1:18000/health/ready 30 || \
    fail "API is not ready; candidate and service state retained for diagnosis"
systemctl enable --now autograder-worker.service
systemctl is-active --quiet autograder-worker.service || fail "evaluation worker did not start"
# B3 的统计消费者：没有它，评测完成事件只会留在 NATS 里，题库的答题统计恒为 0
# （RQ-B-3-30）。它只依赖 PostgreSQL/NATS 与已迁移的 b3 schema，因此在 API 就绪、
# 事件流确保存在之后再启动，并在启动后用 `is-active` 明确判一次成败。
systemctl enable --now autograder-b3-consumer.service
systemctl is-active --quiet autograder-b3-consumer.service || \
    fail "B3 statistics consumer did not start"
systemctl enable cloudflared.service
systemctl restart cloudflared.service
wait_ready https://api.91idc.me/health/ready 12 || \
    fail "public API is not ready; local API remains running"
printf '[autograder-deploy] release %s is ready locally and publicly\n' "$stage_id"
