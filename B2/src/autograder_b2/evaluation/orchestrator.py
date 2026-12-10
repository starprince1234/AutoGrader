"""评测编排：阶段推进 + 运行状态迁移 + 动态执行并发闸门 + "持久化先于报告"。

流水线（每个阶段都**逐阶段持久化**到 `evaluation_runs.stage` 与 `progress_events`）：

```text
queued -> fetching_package -> static_analysis -> security_check -> dynamic_execution
       -> scoring -> reporting -> terminal
```

**流水线按 package 的 `execution.mode` 分派**（设计基线 `MAIN/docs/architecture/unix-homework-evaluation.md`
§3/§6；行为只由 package 的显式声明决定，绝不从标题/标签/路径推断）：

| mode | 工作区 | 静态/安全 | 动态执行 | `invocation_count` |
|---|---|---|---|---|
| `per_case` | 运行级 + 每用例一份 | 执行 | `run_case` 逐用例循环（既有行为） | = 用例数 |
| `single_run` / `ssh_session` | 运行级 + **一份批量工作区** | 执行 | `run_cases` **一次**（过并发闸门一次） | = 1 |
| `email_delivery` | **不准备** | **不适用**（报告写 `not_applicable` / 空静态明细） | `DeliveryVerifier.verify`（不启动沙箱） | = 0 |

批量与投递核验模式**仍逐条写证据与进度帧**（`cases_done` 1..N），但那只是证据条数，
**不得**被解释成执行次数：报告顶层的 `execution.invocation_count` 如实写实际沙箱启动次数。
`email_delivery` 的阶段推进照旧连续（`fetching_package -> dynamic_execution -> scoring -> reporting ->
terminal`），但帧文本明确写"投递核验（不执行代码）"——不假装跑过静态/安全/沙箱。

运行状态机（已锁定，不再设计）：`queued -> {running, rejected, failed}`、`running -> {completed,
rejected, failed}`。允许 `queued` 直达终态，因为静态/安全阻断发生在进入沙箱**之前**；没有运行实体就
无法通过 SSE 发出 `rejected` 终态帧。由此得到四条硬规则（都有测试）：

1. **静态阻断** ⇒ `rejected + static_blocked`：迁移史里**没有** `running`，runner **一次都没被调用**；
2. **安全阻断** ⇒ `rejected + security_blocked`：同上；
3. **执行期沙箱违规** ⇒ `rejected + security_blocked`：此时迁移史里**有** `running`（违规以真的执行过
   为前提），违规明细落 `b2.security_findings`（`detected_in = "runtime"`），**该运行不产生分数**，
   后续用例不再执行。它与第 1/2 条同属"你不该这么写"，**不是** `failed`：把沙箱违规记成技术故障会
   让"代码试图越权"从成绩单上消失；
4. **沙箱不可用** ⇒ `failed + infrastructure_error`（不赖学生）；`completed` 才可能有分数，`score=0`
   只可能出现在 `completed`（0 分是学生结果，不是系统失败）。

并发闸门：动态执行的初始并发上限恒为 `DYNAMIC_CONCURRENCY_LIMIT = 1`（资源账本），由
`DynamicExecutionGate` 以进程内信号量实现并记录峰值——**没有环境变量开关**，行为不随部署变化。

`rejected` **没有领域事件**（拒绝只对提交会话有意义，经 SSE 终态帧送达）；`started`/`progress`/
`completed`/`failed` 经 outbox（`events.outbox.build_event` + `enqueue`）**先写后发**，payload 只含标识、
计数、分数与摘要。outbox 的 `started` 在拿到 package 摘要之后入队，因此事件顺序天然满足
`started -> progress -> completed|failed`。

与 runner 的接线约定（由 runner 实现者确认，此处**只遵守、不另立**）：

- `SubmissionRunInput` 的 `case`/`adapter`/`policy` 必须**原样**是 package 解析结果里的对象
  （`parse_evaluation_package` 产出的用例对象 / `package.adapter` / `package.security_policy`）：runner
  做严格相等校验，自造一个"更严"的策略副本会被判为内部缺陷——收紧策略的能力属于 runner 变更，
  编排层不实现、也不假装实现。
- **每个用例一份 `SubmissionRunInput` 与一份独立工作区**（服务端生成，绝不复用上一个用例的工作区）；
  单文件提交执行其声明路径；多文件入口为 `main.py` / `main.sh`，callable harness 为
  `__b2_harness__.py`），编排层不重复定义、也不得覆盖已存在的同名资产。
- 用例级 **fixture 缺失或摘要不符**在 runner 侧返回 `failure_category=infrastructure_error` 的**证据**
  （不是异常），因为那不是学生的问题：编排层据此把运行落到 `failed`（技术故障），绝不记成学生失败。
- runner 的进程边界接缝（`probe`/`launcher`）是仅测试可见的 keyword-only 参数、默认即生产实现，
  编排层不通过环境变量切换执行后端。
- `duration_ms` 是墙钟测量值、**被排除在 `evidence_digest` 之外**（纳入则永远无法重放）：本层的报告
  摘要同样排除 `duration_ms` 与 `generated_at`，"同绑定摘要 ⇒ 同结果摘要"的断言不比对这两个字段。

编排只依赖 `ports` 里的窄协议：`PackageSource` / `WorkspaceProvider` / `SecurityDecider` / `CaseRunner`。
静态检查调用**已交付**的 `static.analyze_static`（不重写静态规则）；安全判定与沙箱执行由集成方注入
真实实现（本模块的测试用显式标注的替身驱动，见 `tests/test_evaluation_pipeline.py`）。
"""

from __future__ import annotations

import logging
import os
import threading
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Connection, Engine
from sqlalchemy.exc import IntegrityError

from autograder_b2.commentary import store as commentary_store
from autograder_b2.domain.clock import sha256_hex, utc_now
from autograder_b2.domain.envelope import EnvelopeFile, SubmissionEnvelope
from autograder_b2.domain.evidence import (
    BatchRunInput,
    CaseEvidence,
    InternalEvaluationError,
    PackageUnavailableError,
    SandboxUnavailableError,
    SubmissionRunInput,
)
from autograder_b2.domain.security import SecurityDecision
from autograder_b2.domain.static_result import StaticAnalysisResult
from autograder_b2.evaluation import progress, store
from autograder_b2.evaluation.ai_grader import AiGradeResult, AiGradingError, AiLogicGrader
from autograder_b2.evaluation.dual_track import DualTrackScore, combine
from autograder_b2.evaluation.ports import (
    CaseDescriptor,
    CaseRunner,
    DeliveryUnavailableError,
    DeliveryVerificationDefect,
    DeliveryVerifier,
    PackageSource,
    PackageView,
    SecurityDecider,
    WorkspaceProvider,
)
from autograder_b2.evaluation.progress import (
    EVENT_COMPLETED,
    EVENT_FAILED,
    EVENT_PROGRESS,
    EVENT_REJECTED,
    ProgressFrame,
    schema_conflict,
)
from autograder_b2.evaluation.report import (
    ReportBinding,
    ReportExecution,
    ReportInputs,
    build_report,
)
from autograder_b2.evaluation.scoring import ScoreBreakdown, score_ai_run, score_run
from autograder_b2.events.outbox import (
    EVALUATION_COMPLETED,
    EVALUATION_FAILED,
    EVALUATION_PROGRESS,
    EVALUATION_STARTED,
    build_event,
    enqueue,
)
from autograder_b2.logging.context import bind_context, bind_operation
from autograder_b2.logging.logger import log_dependency_unavailable, log_event
from autograder_b2.static import analyze_static

#: 编排层 logger（日志名即身份；`logger` 是白名单字段）。
logger = logging.getLogger("autograder_b2.evaluation.orchestrator")

#: 动态执行的初始并发上限（资源账本：单并发作业 ≤96 MB RSS / 0.45 vCPU）。
#: **常量**而非配置项：并发上限是资源承诺，不允许被环境变量悄悄改掉。
DYNAMIC_CONCURRENCY_LIMIT = 1

#: 交给安全判定端口的单个源码文件读取上限（超出即视为工作区异常，不做截断式判定）。
SOURCE_READ_LIMIT = 1 << 20

#: 脱敏后的固定告知文本（绝不回显异常原文：其中可能含内部绝对路径）。
MESSAGE_STATIC_BLOCKED = "静态检查发现阻断级问题：评测被拒绝，未进入沙箱执行。"
MESSAGE_SECURITY_BLOCKED = "安全检查发现高危行为：评测被拒绝，未进入沙箱执行。"
MESSAGE_SANDBOX_VIOLATION = (
    "沙箱执行期发现安全违规（被囚程序触发了沙箱的拒绝判定）：本次评测被拒绝，"
    "这不是技术故障；违规明细已记入安全发现。"
)
MESSAGE_SANDBOX_UNAVAILABLE = "沙箱不可用：本次评测未能执行，这不是学生代码的问题。"
MESSAGE_PACKAGE_UNAVAILABLE = "评测包不可获取或不可解析：本次评测未能执行，不是学生代码的问题。"
MESSAGE_WORKSPACE_UNAVAILABLE = "提交工作区不可用：本次评测未能执行。"
MESSAGE_SECURITY_UNAVAILABLE = "安全判定不可用：本次评测未能执行。"
MESSAGE_SECURITY_UNCHECKED = "安全判定未完成（存在未执行的必需检查项）：不以「未检查」充当通过。"
MESSAGE_STATIC_NOT_CHECKED = (
    "静态检查未完成（存在未执行的必需检查项，整体未执行也属于此情形）："
    "不以「未检查」充当通过，评测终止。"
)
MESSAGE_CASE_TECHNICAL_FAILURE = "用例输入资产缺失或摘要不符：属技术故障，不计入学生失败。"
MESSAGE_DELIVERY_UNAVAILABLE = (
    "邮件投递核验依赖不可用（收件链路心跳过期或未配置）：本次评测未能完成，不是学生的问题。"
)
MESSAGE_DELIVERY_EVIDENCE_DEFECT = (
    "邮件投递核验返回的证据与 package 声明的用例不一致：属评测内部缺陷，本次评测未能完成。"
)
MESSAGE_INTERNAL_DEFECT = "评测内部缺陷：本次评测未能完成，已记录迁移原因，不计入学生成绩。"
MESSAGE_PERSIST_FAILED = "结果未成功持久化：不对外声称评测完成（报告可读等价于结果已落库）。"
MESSAGE_SCHEMA_CONFLICT = "数据库约束与契约语义冲突：拒绝写入不真实值，评测未完成。"


class OrchestrationError(RuntimeError):
    """编排层的失败基类（对外状态通过终态迁移与帧表达，不吞异常）。"""


class InfrastructureError(OrchestrationError):
    """技术性失败：沙箱/依赖/工作区不可用（`failed + infrastructure_error`）。

    `invocations`/`evidence_written` 记录**已经发生的事实**：批量执行里某条用例证据是
    `infrastructure_error`（fixture 缺失/摘要不符）时，沙箱其实已经启动过、前面的证据也已经落库；
    终态 `EvaluationOutcome` 必须如实报告这两个数，而不是一律报 0。
    """

    def __init__(self, message: str, *, invocations: int = 0, evidence_written: int = 0) -> None:
        super().__init__(message)
        self.invocations = invocations
        self.evidence_written = evidence_written


class InternalDefectError(OrchestrationError):
    """评测内部缺陷（`failed + internal_error`）。"""


class _Blocked(Exception):
    """内部控制流：静态/安全阻断（这不是"失败"，而是"拒绝"）。

    `invocations`/`evidence_written` 记录**拒绝发生时已经发生的事实**：执行期拒绝（沙箱违规）可能
    已经跑过若干个用例并落了证据，`EvaluationOutcome` 必须如实反映，而不是一律报 0。
    """

    def __init__(
        self,
        *,
        reason: str,
        message: str,
        invocations: int = 0,
        evidence_written: int = 0,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.invocations = invocations
        self.evidence_written = evidence_written


def _not_applicable_static(language: str) -> StaticAnalysisResult:
    """`email_delivery` 的静态检查结论：**不适用**（该模式不执行代码）。

    报告契约的 `static_findings` 没有状态位，因此这里用一份"零检查、零发现"的结果表达它；
    真正的"不适用"由报告的 `execution.mode` 与 `security_conclusion.status=not_applicable` 共同表达。
    `checks=()` 保证任何"未检查"推导都不会把它当成"检查过且干净"（静态阶段本身不会运行，
    `_run_static` 的 fail-closed 判据也不适用）。
    """
    return StaticAnalysisResult(
        language=language,  # type: ignore[arg-type] - package 已按契约校验为 python|bash
        checks=(),
        findings=(),
        blocking=False,
        error_count=0,
        warning_count=0,
        info_count=0,
        result_digest=sha256_hex(
            b"b2.evaluation.static:not_applicable:email_delivery"
        ),
    )


def _not_applicable_security() -> SecurityDecision:
    """`email_delivery` 的安全判定占位：**不适用**（不执行代码，也不读取学生源码做静态判定）。

    `SecurityDecision` 的三态词表里没有 `not_applicable`（三态语义是"检查过/未查到/没检查"），
    因此这里用一个"无发现、不阻断、无未检查项"的占位对象，让评分的前置校验通过；报告层**不使用**
    它的 `status`——`ReportInputs.security_not_applicable=True` 会让报告写 `not_applicable`。
    这个占位对象不落库（`_run_security` 不会被调用，`security_status` 保持 NULL = 没走到安全判定），
    也不进日志/事件。
    """
    return SecurityDecision(
        status="not_found",
        findings=(),
        blocking=False,
        covered=(),
        unchecked=(),
        rationale="email_delivery 不执行代码，安全检查不适用（not_applicable）。",
    )


class DynamicExecutionGate:
    """动态执行并发闸门（资源账本）：容量固定、记录峰值。

    同进程用 `BoundedSemaphore`；生产运行时同时配置共享文件锁，协调 API 与独立 worker。
    `peak` 是本进程内的峰值，不代表跨进程全局计数。
    """

    def __init__(self, capacity: int = DYNAMIC_CONCURRENCY_LIMIT, *, lock_path: Path | None = None) -> None:
        if capacity < 1:
            raise ValueError("并发容量必须 >= 1")
        self._capacity = capacity
        if lock_path is not None and capacity != 1:
            raise ValueError("cross-process sandbox lock requires capacity 1")
        self._lock_path = lock_path
        self._semaphore = threading.BoundedSemaphore(capacity)
        self._lock = threading.Lock()
        self._current = 0
        self._peak = 0
        self._acquisitions = 0

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def current(self) -> int:
        with self._lock:
            return self._current

    @property
    def peak(self) -> int:
        with self._lock:
            return self._peak

    @property
    def acquisitions(self) -> int:
        with self._lock:
            return self._acquisitions

    def reset_peak(self) -> None:
        with self._lock:
            self._peak = self._current

    @contextmanager
    def hold(self) -> Iterator[None]:
        """占住一个并发额度（一个沙箱作业）；退出时必然归还。"""
        self._semaphore.acquire()
        try:
            with self._cross_process_lock():
                with self._lock:
                    self._current += 1
                    self._acquisitions += 1
                    self._peak = max(self._peak, self._current)
                try:
                    yield
                finally:
                    with self._lock:
                        self._current -= 1
        finally:
            self._semaphore.release()

    @contextmanager
    def _cross_process_lock(self) -> Iterator[None]:
        if self._lock_path is None:
            yield
            return
        if os.name != "posix":
            raise SandboxUnavailableError("cross-process sandbox coordination requires POSIX")
        import fcntl

        try:
            self._lock_path.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(self._lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        except OSError as error:
            raise SandboxUnavailableError("sandbox coordination lock is unavailable") from error
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


@dataclass(frozen=True, slots=True)
class EvaluationOutcome:
    """一次编排的结果。

    `score`/`is_pass`/`result_digest`/`report` **只在**结果已持久化（`completed`）时非空——未完成的
    评测绝不以 0 分呈现，也绝不给出报告。

    `runner_invocations` 是**实际启动的沙箱次数**（设计基线 §6）：`per_case` = 用例数、
    `single_run`/`ssh_session` = 1、`email_delivery` = 0；`case_evidence_written` 是已落库的证据条数。
    两者不可互相推导：批量执行的一次调用可以产出 N 条证据。
    """

    evaluation_run_id: str
    state: str
    stage: str
    terminal_reason: str | None
    score: Decimal | None
    is_pass: bool | None
    result_digest: str | None
    report: Mapping[str, object] | None
    runner_invocations: int
    case_evidence_written: int
    message: str | None = None

    @property
    def is_terminal(self) -> bool:
        return self.state in store.RUN_TERMINAL_STATES


class EvaluationOrchestrator:
    """把一次已接收的提交推进到终态（`completed`/`rejected`/`failed`）。"""

    def __init__(
        self,
        *,
        engine: Engine,
        package_source: PackageSource,
        workspace_provider: WorkspaceProvider,
        security: SecurityDecider,
        runner: CaseRunner,
        delivery: DeliveryVerifier | None = None,
        gate: DynamicExecutionGate | None = None,
        ai_grader: AiLogicGrader | None = None,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._engine = engine
        self._packages = package_source
        self._workspaces = workspace_provider
        self._security = security
        self._runner = runner
        self._delivery = delivery
        self._gate = DynamicExecutionGate() if gate is None else gate
        self._ai_grader = ai_grader
        self._now = now

    # --- 只读入口（SSE/报告路由由集成方注册，这里只提供服务函数） ----------------------

    @property
    def gate(self) -> DynamicExecutionGate:
        return self._gate

    def read_report(self, evaluation_run_id: str) -> Mapping[str, object] | None:
        """读取已持久化的报告（没有 `evaluation_results` 行就返回 `None`，绝不当场重算）。"""
        with self._engine.connect() as connection:
            return store.read_report(connection, evaluation_run_id)

    def read_frames(
        self, evaluation_run_id: str, *, after: int = 0, limit: int = progress.MAX_FRAME_BATCH
    ) -> list[ProgressFrame]:
        """读取进度帧（`sequence > after`，供 SSE 路由断线重连）。"""
        with self._engine.connect() as connection:
            return progress.read_frames(
                connection, evaluation_run_id=evaluation_run_id, after=after, limit=limit
            )

    def frame_stream(
        self,
        evaluation_run_id: str,
        *,
        after: int = 0,
        poll_interval: float = 0.25,
        idle_timeout: float = 30.0,
        heartbeat_interval: float | None = None,
    ) -> Iterator[ProgressFrame | None]:
        """SSE 帧生成器（语义与签名见 `progress.frame_stream`）。"""
        return progress.frame_stream(
            engine=self._engine,
            evaluation_run_id=evaluation_run_id,
            after=after,
            poll_interval=poll_interval,
            idle_timeout=idle_timeout,
            heartbeat_interval=heartbeat_interval,
        )

    def read_history(self, evaluation_run_id: str) -> list[store.RunTransitionRecord]:
        """读取运行迁移史（按显式序号，不按时间戳）。"""
        with self._engine.connect() as connection:
            return store.run_history(connection, evaluation_run_id)

    # --- 主流水线 ---------------------------------------------------------------------

    def run(self, submission: SubmissionEnvelope) -> EvaluationOutcome:
        """推进一次评测：创建运行实体 → 逐阶段推进 → 终态（含持久化的报告）。

        每个阶段在**同一个日志上下文**（`bind_operation` 绑定的 `correlation_id`）里推进，并用
        `bind_context(stage=...)` 只换阶段名——于是"接收 → 静态 → 安全 → 动态 → 报告"的日志都带同一个
        `correlation_id`，可凭它串起全链路（RQ-B-2-99 场景 2-99-C）。日志只写白名单字段（标识、阶段、
        计数、结论），绝不写源码/参考答案/隐藏用例/凭据/内部路径。

        模式分派：`per_case` 走既有逐用例流水线；`single_run`/`ssh_session` 在通过静态/安全后
        只准备**一份**批量工作区并调用一次批量入口；`email_delivery` 跳过工作区/静态/安全/沙箱，
        走投递核验（不执行代码），报告里静态明细为空、安全结论显式 `not_applicable`。
        """
        run_id = self._create_run(submission, self._now())
        invocations = 0
        evidence_written = 0
        workspace: Path | None = None
        with bind_operation(
            correlation_id=submission.correlation_id,
            submission_id=submission.submission_id,
            evaluation_run_id=run_id,
            stage="evaluation",
        ):
            log_event(logger, "evaluation.run_started", fields={"state": "queued"})
            try:
                with self._stage("package_fetch"):
                    view = self._fetch_package(submission, run_id)
                mode = view.execution.mode
                ai_result: AiGradeResult | None = None
                dual: DualTrackScore | None = None
                if mode == "email_delivery":
                    # 该模式不执行代码：静态/安全不适用（报告里显式写 not_applicable，不是 not_checked）。
                    static = _not_applicable_static(view.language)
                    security = _not_applicable_security()
                    with self._stage("dynamic_execution"):
                        evidences, invocations = self._run_delivery(submission, run_id, view)
                    evidence_written = len(evidences)
                    with self._stage("scoring", count=invocations):
                        breakdown = self._run_scoring(
                            submission, run_id, view, evidences, static, security, mode=mode
                        )
                elif self._ai_grader is not None:
                    with self._stage("workspace_prepare"):
                        workspace = self._prepare_workspace(submission, run_id)
                    with self._stage("static_analysis"):
                        static = self._run_static(
                            submission, run_id, view, workspace
                        )
                    with self._stage("security_decision"):
                        security = self._run_security(submission, run_id, view, workspace)
                    sources = self._read_sources(workspace, submission.files)
                    if view.cases_total > 0:
                        # 双轨（ADR-0019）：用例轨先在沙箱里真跑，AI 轨只提供自己的分。
                        # 逐用例证据必须来自真实执行——用 AI 的结论伪造 passed 会让"通过了几个
                        # 用例"变成模型说法，那正是双轨要消除的东西。
                        with self._stage("dynamic_execution"):
                            evidences, invocations = self._run_dynamic(submission, run_id, view)
                        with self._stage("scoring", count=invocations):
                            breakdown = self._run_scoring(
                                submission, run_id, view, evidences, static, security, mode=mode
                            )
                        ai_result = self._run_ai_only(
                            submission, run_id, view, static, security, sources, evidences
                        )
                    else:
                        # 历史遗留题没有用例：AI-only，权重由 dual_track 整体归给 AI 轨。
                        evidences, invocations, breakdown, ai_result = self._run_ai_grading(
                            submission, run_id, view, static, security, sources
                        )
                    dual = combine(
                        case_score=breakdown.score,
                        case_max=breakdown.max_score,
                        ai_score=ai_result.score,
                        grading_prompt=ai_result.grading_prompt,
                    )
                    evidence_written = len(evidences)
                else:
                    with self._stage("workspace_prepare"):
                        workspace = self._prepare_workspace(submission, run_id)
                    with self._stage("static_analysis"):
                        static = self._run_static(submission, run_id, view, workspace)
                    with self._stage("security_decision"):
                        security = self._run_security(submission, run_id, view, workspace)
                    with self._stage("dynamic_execution"):
                        evidences, invocations = self._run_dynamic(submission, run_id, view)
                    evidence_written = len(evidences)
                    with self._stage("scoring", count=invocations):
                        breakdown = self._run_scoring(
                            submission, run_id, view, evidences, static, security, mode=mode
                        )
                with self._stage("reporting", count=invocations):
                    outcome = self._run_reporting(
                        submission,
                        run_id,
                        view,
                        static,
                        security,
                        evidences,
                        breakdown,
                        invocations=invocations,
                        execution=ReportExecution(
                            mode=mode,
                            invocation_count=invocations,
                            evidence_count=len(evidences),
                        ),
                        security_not_applicable=mode == "email_delivery",
                        dual=dual,
                    )
                if ai_result is not None:
                    self._persist_ai_commentary(
                        run_id,
                        ai_result,
                        breakdown,
                        advisory_score=(
                            dual.ai_score if dual is not None and dual.ai_available else None
                        ),
                    )
                log_event(
                    logger,
                    "evaluation.run_completed",
                    fields={
                        "state": "completed",
                        "count": invocations,
                        "passed": outcome.is_pass,
                    },
                )
                return outcome
            except _Blocked as blocked:
                outcome = self._finish_rejected(
                    submission,
                    run_id,
                    reason=blocked.reason,
                    message=blocked.message,
                    invocations=blocked.invocations,
                    evidence_written=blocked.evidence_written,
                )
                log_event(
                    logger,
                    "evaluation.run_rejected",
                    level=logging.WARNING,
                    fields={"state": "rejected", "decision": blocked.reason},
                )
                return outcome
            except InfrastructureError as error:
                outcome = self._finish_failure(
                    submission,
                    run_id,
                    terminal_reason="infrastructure_error",
                    message=str(error),
                    invocations=max(invocations, error.invocations),
                    evidence_written=max(evidence_written, error.evidence_written),
                )
                log_event(
                    logger,
                    "evaluation.run_failed",
                    level=logging.ERROR,
                    fields={"state": "failed", "error_category": "infrastructure_error"},
                )
                return outcome
            except InternalDefectError as error:
                outcome = self._finish_failure(
                    submission,
                    run_id,
                    terminal_reason="internal_error",
                    message=str(error),
                    invocations=invocations,
                    evidence_written=evidence_written,
                )
                log_event(
                    logger,
                    "evaluation.run_failed",
                    level=logging.ERROR,
                    fields={"state": "failed", "error_category": "internal_error"},
                )
                return outcome
            finally:
                if workspace is not None:
                    self._workspaces.release(workspace)

    # --- 阶段实现 ---------------------------------------------------------------------

    @contextmanager
    def _stage(self, name: str, **fields: object) -> Iterator[None]:
        """把一段阶段执行包进日志上下文，并在**成功后**记一条阶段完成日志。

        阶段名进 `bind_context`（于是该阶段内的所有日志行都带 `stage`），完成日志只写白名单字段
        （阶段名 + 计数类），绝不写源码/参考答案/隐藏用例/凭据/内部路径。阶段抛异常时不记"完成"
        （失败由终态日志如实呈现），异常**原样传播**（不吞）。
        """
        with bind_context(stage=name):
            yield
            log_event(logger, "evaluation.stage_completed", fields={"stage": name, **fields})

    def _create_run(self, submission: SubmissionEnvelope, moment: datetime) -> str:
        """创建运行实体（`queued`）并写下第一帧与第一行迁移史。"""
        with self._engine.begin() as connection:
            run_id = store.create_run(
                connection,
                submission_id=submission.submission_id,
                question_version_id=submission.question_version_id,
                submission_digest=submission.submission_digest,
                occurred_at=moment,
            )
            progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="queued",
                stage="queued",
                occurred_at=moment,
                cases_done=0,
                message="已接收提交，进入评测队列。",
            )
        return run_id

    def _fetch_package(self, submission: SubmissionEnvelope, run_id: str) -> PackageView:
        """阶段 `fetching_package`：取 package；摘要就绪后才入队 `started` 事件。"""
        moment = self._now()
        self._enter_stage(
            submission,
            run_id,
            stage="fetching_package",
            state="queued",
            moment=moment,
            message="获取评测包。",
            emit_event=False,
        )
        try:
            view = self._packages.fetch(
                evaluation_run_id=run_id, question_version_id=submission.question_version_id
            )
        except Exception as error:  # 依赖方任何异常都归类为技术失败
            raise InfrastructureError(MESSAGE_PACKAGE_UNAVAILABLE) from error
        moment = self._now()
        mode = view.execution.mode
        if mode == "email_delivery":
            # 该模式不执行代码：下一阶段直接是投递核验（不假装开始了静态/安全检查）。
            next_stage = "dynamic_execution"
            readiness_message = "评测包就绪，开始投递核验（不执行代码）。"
        else:
            next_stage = "static_analysis"
            readiness_message = "评测包就绪，开始静态检查。"
        with self._engine.begin() as connection:
            store.bind_digests(
                connection,
                evaluation_run_id=run_id,
                package_digest=view.package_digest,
                runner_policy_digest=view.runner_policy_digest,
                environment_digest=view.environment_digest,
                question_version_binding=view.question_version_binding,
                occurred_at=moment,
            )
            store.update_counts(
                connection,
                evaluation_run_id=run_id,
                cases_total=view.cases_total,
                cases_done=0,
                occurred_at=moment,
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="queued",
                stage=next_stage,
                occurred_at=moment,
                cases_total=view.cases_total,
                cases_done=0,
                message=readiness_message,
            )
            self._enqueue(
                connection,
                subject=EVALUATION_STARTED,
                submission=submission,
                occurred_at=moment,
                payload={
                    "submission_id": submission.submission_id,
                    "evaluation_run_id": run_id,
                    "question_version_id": submission.question_version_id,
                    "stage": next_stage,
                    "package_digest": view.package_digest,
                    "runner_policy_digest": view.runner_policy_digest,
                    "environment_digest": view.environment_digest,
                },
                deduplication_key=f"{run_id}:started",
            )
            self._enqueue_progress(
                connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
            )
        return view

    def _prepare_workspace(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        *,
        case_id: str | None = None,
        batch: bool = False,
    ) -> Path:
        """准备工作区。

        `case_id=None` 是运行级（静态/安全用）；非空是该用例的独立沙箱工作区；
        `batch=True` 是 `single_run`/`ssh_session` 一次批量执行唯一的那份工作区。
        """
        try:
            if not batch:
                return self._workspaces.prepare(
                    submission_id=submission.submission_id,
                    evaluation_run_id=run_id,
                    files=submission.files,
                    case_id=case_id,
                )
            # 只有批量模式才传 `batch=`：逐用例/运行级路径保持既有调用形态（不改动无关实现）。
            return self._workspaces.prepare(
                submission_id=submission.submission_id,
                evaluation_run_id=run_id,
                files=submission.files,
                case_id=case_id,
                batch=True,
            )
        except Exception as error:  # 工作区不可用是技术失败，不是学生的错
            raise InfrastructureError(MESSAGE_WORKSPACE_UNAVAILABLE) from error

    def _run_static(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        workspace: Path,
        *,
        block_on_static: bool = True,
    ) -> StaticAnalysisResult:
        """阶段 `static_analysis`：调用**已交付的** `analyze_static`（不重写静态规则）。"""
        try:
            result = analyze_static(
                workspace=workspace,
                files=[item.path for item in submission.files],
                language=view.language,
            )
        except Exception as error:  # 静态检查自身异常按内部缺陷处理
            raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error
        moment = self._now()
        blocked = result.blocking
        unchecked = tuple(check.checker for check in result.checks if check.status == "not_checked")
        stage = "static_analysis" if ((blocked and block_on_static) or unchecked) else "security_check"
        if blocked and block_on_static:
            message = "静态检查发现阻断级问题。"
        elif blocked:
            message = f"静态检查提示 {result.error_count} 个语法或规则问题，将交由 AI 逻辑评分综合判定。"
        elif unchecked:
            message = (
                "静态检查未完成：以下必需检查未执行（" + "、".join(unchecked) + "），"
                "不得以「未检查」充当通过，评测终止。"
            )
        else:
            message = f"静态检查完成：{result.error_count} 个错误、{result.warning_count} 个警告。"
        with self._engine.begin() as connection:
            store.record_static_findings(
                connection, evaluation_run_id=run_id, result=result, occurred_at=moment
            )
            store.advance_stage(
                connection, evaluation_run_id=run_id, stage=stage, occurred_at=moment
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="queued",
                stage=stage,
                occurred_at=moment,
                cases_total=view.cases_total,
                cases_done=0,
                message=message,
            )
            self._enqueue_progress(
                connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
            )
        if blocked and block_on_static:
            raise _Blocked(reason="static_blocked", message=MESSAGE_STATIC_BLOCKED)
        if unchecked:
            # 与安全层同样的语义：未检查 ⇒ 技术失败（`failed` + `infrastructure_error`），
            # **不是** `static_blocked`——我们没有"发现"任何东西，我们只是没能检查。
            raise InfrastructureError(MESSAGE_STATIC_NOT_CHECKED)
        return result

    def _run_security(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        workspace: Path,
    ) -> SecurityDecision:
        """阶段 `security_check`：三态结论；阻断 ⇒ rejected，未检查 ⇒ failed（fail-closed）。"""
        sources = self._read_sources(workspace, submission.files)
        try:
            decision = self._security.decide(
                evaluation_run_id=run_id, files=sources, language=view.language
            )
        except Exception as error:  # 安全判定不可用是技术失败，绝不等于放行
            raise InfrastructureError(MESSAGE_SECURITY_UNAVAILABLE) from error
        moment = self._now()
        blocked = decision.blocking
        unchecked = bool(decision.unchecked)
        stage = "security_check" if (blocked or unchecked) else "dynamic_execution"
        with self._engine.begin() as connection:
            store.record_security_findings(
                connection, evaluation_run_id=run_id, decision=decision, occurred_at=moment
            )
            # 三态结论**原样落库**（评测链之外的消费者只有一个：评语轨的白名单输入）。
            # `not_checked` 与 `not_found` 在这里就分开，下游不必也不能从 findings 的行数去猜。
            store.record_security_conclusion(
                connection, evaluation_run_id=run_id, status=decision.status, occurred_at=moment
            )
            store.advance_stage(
                connection, evaluation_run_id=run_id, stage=stage, occurred_at=moment
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="queued",
                stage=stage,
                occurred_at=moment,
                cases_total=view.cases_total,
                cases_done=0,
                message=f"安全检查结论：{decision.status}。",
            )
            self._enqueue_progress(
                connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
            )
        if blocked:
            raise _Blocked(reason="security_blocked", message=MESSAGE_SECURITY_BLOCKED)
        if unchecked:
            raise InfrastructureError(MESSAGE_SECURITY_UNCHECKED)
        return decision

    def _run_dynamic(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
    ) -> tuple[tuple[CaseEvidence, ...], int]:
        """阶段 `dynamic_execution`：按 `execution.mode` 分派执行并即时落证据。

        返回 `(证据, 实际沙箱启动次数)`：`per_case` 每个用例一次；`single_run`/`ssh_session`
        **一次批量执行**产出全部证据（`invocation_count=1`）。批量执行仍逐条写证据/进度帧，
        但那只是证据条数，不是执行次数。
        """
        mode = view.execution.mode
        if mode == "per_case":
            self._enter_dynamic_stage(
                submission, run_id, view, mode=mode, message="进入沙箱执行。"
            )
            evidences = self._run_per_case(submission, run_id, view)
            return evidences, len(evidences)
        if mode not in ("single_run", "ssh_session"):
            raise InternalDefectError(
                f"{MESSAGE_INTERNAL_DEFECT}（未知的批量执行模式：{mode!r}）"
            )
        self._enter_dynamic_stage(
            submission,
            run_id,
            view,
            mode=mode,
            message="进入沙箱执行（一次批量执行：本次运行的多个用例共用它）。",
        )
        batch_workspace = self._prepare_workspace(submission, run_id, batch=True)
        try:
            batch = BatchRunInput(
                submission_id=submission.submission_id,
                evaluation_run_id=run_id,
                correlation_id=submission.correlation_id,
                workspace=batch_workspace,
                files=tuple(submission.files),
                cases=tuple(case.handle for case in view.ordered_cases()),  # type: ignore[arg-type]
                adapter=view.adapter_handle,  # type: ignore[arg-type] - 不透明句柄
                policy=view.policy_handle,  # type: ignore[arg-type] - 不透明句柄
            )
            with self._runner_failure_scope(), self._gate.hold():
                evidences = self._runner.run_cases(view.handle, batch)
        finally:
            self._workspaces.release(batch_workspace)
        ordered = self._validate_evidence_set(view, evidences, source=f"{mode} batch")
        # 一次批量执行 = 一次沙箱启动；证据条数由 package 声明。
        self._record_evidences(submission, run_id, view, ordered, invocations=1)
        return ordered, 1

    def _run_per_case(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
    ) -> tuple[CaseEvidence, ...]:
        """`per_case`：逐用例过闸门执行、逐条落证据（既有行为不变）。"""
        evidences: list[CaseEvidence] = []
        for done, case in enumerate(view.ordered_cases(), start=1):
            case_workspace = self._prepare_workspace(submission, run_id, case_id=case.case_id)
            try:
                evidence = self._execute_case(submission, run_id, view, case_workspace, case)
            finally:
                self._workspaces.release(case_workspace)
            # 该用例已经被调用过（无论结果如何都算一次调用）；已落库的证据数是此前完成的用例数。
            self._escalate_case_outcome(
                run_id,
                evidence,
                invocations=len(evidences) + 1,
                evidence_written=len(evidences),
            )
            self._record_evidence(submission, run_id, view, evidence, done)
            evidences.append(evidence)
        return tuple(evidences)

    def _run_ai_grading(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        static: StaticAnalysisResult,
        security: SecurityDecision,
        sources: Mapping[str, str],
    ) -> tuple[tuple[CaseEvidence, ...], int, ScoreBreakdown, AiGradeResult]:
        """阶段 `dynamic_execution` + `scoring`（统一 AI 逻辑评分模式）。"""
        assert self._ai_grader is not None
        with self._stage("dynamic_execution"):
            self._enter_dynamic_stage(
                submission,
                run_id,
                view,
                mode=view.execution.mode,
                message="正在进行 AI 逻辑评分...",
            )
            try:
                ai_result = self._ai_grader.grade(
                    question_version_id=submission.question_version_id,
                    language=view.language,
                    static=static,
                    sources=sources,
                )
            except AiGradingError as error:
                raise InfrastructureError(str(error)) from error
        with self._stage("scoring", count=1):
            self._enter_stage(
                submission,
                run_id,
                stage="scoring",
                state="running",
                moment=self._now(),
                message="核算 AI 逻辑分值。",
                cases_total=view.cases_total,
                cases_done=view.cases_total,
            )
            try:
                breakdown = score_ai_run(
                    cases=view.ordered_cases(),
                    raw_score=ai_result.score,
                    static=static,
                    security=security,
                    summary_note=ai_result.summary,
                )
            except Exception as error:
                raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error

        ordered_cases = view.ordered_cases()
        awards_by_ordinal = {award.ordinal: award for award in breakdown.awards}
        feedback_digest = sha256_hex(ai_result.formatted_feedback.encode("utf-8"))
        empty_digest = sha256_hex(b"")
        summary_msg = f"AI 逻辑评分：{ai_result.summary}"[:1000]
        feedback_excerpt = ai_result.formatted_feedback[:2000]
        evidences: list[CaseEvidence] = []
        moment = self._now()
        with self._engine.begin() as connection:
            for done, case in enumerate(ordered_cases, start=1):
                award = awards_by_ordinal[case.ordinal]
                evidence_digest = sha256_hex(
                    f"{run_id}:{case.case_id}:{case.ordinal}:{award.awarded}:{feedback_digest}".encode()
                )
                evidence = CaseEvidence(
                    case_id=case.case_id,
                    ordinal=case.ordinal,
                    weight=case.weight,
                    passed=award.passed,
                    failure_category=None,
                    input_digest=submission.submission_digest,
                    stdout_digest=feedback_digest,
                    stderr_digest=empty_digest,
                    actual_output_excerpt=feedback_excerpt,
                    expected_output_excerpt=None,
                    exit_code=0,
                    duration_ms=ai_result.duration_ms,
                    resource_limit_hit=None,
                    sandbox_violations=(),
                    message=summary_msg,
                    evidence_digest=evidence_digest,
                )
                store.record_case_evidence(
                    connection,
                    evaluation_run_id=run_id,
                    evidence=evidence,
                    awarded=award.awarded,
                    occurred_at=moment,
                )
                frame = progress.append_frame(
                    connection,
                    evaluation_run_id=run_id,
                    event=EVENT_PROGRESS,
                    state="running",
                    stage="scoring",
                    occurred_at=moment,
                    cases_total=view.cases_total,
                    cases_done=done,
                    message=f"AI 逻辑评测完成：综合得分 {breakdown.score}/{breakdown.max_score}。",
                )
                self._enqueue_progress(
                    connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
                )
                evidences.append(evidence)
        return tuple(evidences), 1, breakdown, ai_result

    def _run_ai_only(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        static: StaticAnalysisResult,
        security: SecurityDecision,
        sources: Mapping[str, str],
        evidences: Sequence[CaseEvidence],
    ) -> AiGradeResult:
        """双轨里的 AI 轨：只取"AI 逻辑评分"的分与评语，**不**写逐用例证据。

        双轨的逐用例证据必须来自真实沙箱执行（`_run_dynamic`）。这里若像
        `_run_ai_grading` 那样按 AI 结论给每个用例编 `passed`，报告里的"通过几个用例"就变
        成了模型说法——与"用例轨是确定性证据"直接矛盾。
        """
        assert self._ai_grader is not None
        # 进度的 stage 词表由契约固定（queued/fetching_package/static_analysis/
        # security_check/dynamic_execution/scoring/reporting/terminal）。AI 轨属于"产出评测"的
        # 一部分，因此归到 dynamic_execution 并用自己的 message 区分，不新造 stage。
        with self._stage("dynamic_execution"):
            self._enter_stage(
                submission,
                run_id,
                stage="dynamic_execution",
                state="running",
                moment=self._now(),
                message="正在做 AI 逻辑评分（双轨中的 AI 轨）。",
                cases_total=view.cases_total,
                cases_done=view.cases_total,
            )
            try:
                return self._ai_grader.grade(
                    question_version_id=submission.question_version_id,
                    language=view.language,
                    static=static,
                    sources=sources,
                    case_summary=_case_summary(evidences),
                )
            except AiGradingError as error:
                raise InfrastructureError(str(error)) from error

    def _persist_ai_commentary(
        self,
        run_id: str,
        ai_result: AiGradeResult,
        breakdown: ScoreBreakdown,
        *,
        advisory_score: Decimal | None = None,
    ) -> None:
        """将 AI 逻辑评分的详细反馈自动落入 ``evaluation_commentaries`` 供师生直接查看。"""
        moment = self._now()
        try:
            with self._engine.begin() as connection:
                commentary_store.begin_generation(
                    connection,
                    evaluation_run_id=run_id,
                    provider=ai_result.provider,
                    model=ai_result.model,
                    prompt_version=ai_result.prompt_version,
                    input_scope=(
                        "stem_markdown",
                        "reference_answers",
                        "grading_prompt",
                        "static_findings",
                        "student_sources",
                    ),
                    occurred_at=moment,
                )
                commentary_store.finish_generation(
                    connection,
                    evaluation_run_id=run_id,
                    text=ai_result.formatted_feedback,
                    advisory=commentary_store.AdvisoryScore(
                        # 双轨时这条评语记录的是 **AI 轨** 的分（0~100）；AI 轨未参与时退回
                        # 用例轨，保持"没有 AI 分就不要写一个 AI 分"的含义。
                        score=(
                            advisory_score
                            if advisory_score is not None
                            else breakdown.score
                        ),
                        max_score=(
                            Decimal(100)
                            if advisory_score is not None
                            else breakdown.max_score
                        ),
                        rationale=(ai_result.summary or "AI 逻辑评分完成。")[:2000],
                        confidence="high",
                    ),
                    occurred_at=moment,
                )
        except Exception:
            logger.warning("Failed to persist automatic AI commentary for run %s", run_id, exc_info=True)

    def _run_delivery(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
    ) -> tuple[tuple[CaseEvidence, ...], int]:
        """`email_delivery`：不准备/不释放工作区、不跑静态/安全/沙箱，调用投递核验端口。

        计数语义：该模式**不启动沙箱**，因此返回 `invocation_count=0`；证据仍按 package 逐用例
        产出（一条对应一个 `email_check` 断言）。依赖故障（心跳过期/未配置）不是学生失败：
        映射为 `InfrastructureError`，由运行终态 `failed(infrastructure_error)` 承担。
        """
        self._enter_dynamic_stage(
            submission, run_id, view, mode="email_delivery", message="进入投递核验（不执行代码）。"
        )
        if self._delivery is None:
            # 依赖没装配也是依赖不可用：留日志、落 failed(infrastructure_error)，绝不静默跳过核验。
            log_dependency_unavailable(
                logger,
                dependency="email-delivery",
                error=DeliveryUnavailableError("the delivery verifier is not configured"),
                stage="dynamic_execution",
                reason="delivery verifier is not wired into the orchestrator",
            )
            raise InfrastructureError(MESSAGE_DELIVERY_UNAVAILABLE)
        try:
            evidences = self._delivery.verify(view.handle, submission)
        except DeliveryUnavailableError as error:
            log_dependency_unavailable(
                logger,
                dependency="email-delivery",
                error=error,
                stage="dynamic_execution",
            )
            raise InfrastructureError(MESSAGE_DELIVERY_UNAVAILABLE) from error
        except DeliveryVerificationDefect as error:
            raise InternalDefectError(MESSAGE_DELIVERY_EVIDENCE_DEFECT) from error
        except Exception as error:
            raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error
        ordered = self._validate_evidence_set(view, evidences, source="email_delivery verification")
        self._record_evidences(submission, run_id, view, ordered, invocations=0)
        return ordered, 0

    def _enter_dynamic_stage(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        *,
        mode: str,
        message: str,
    ) -> None:
        """`queued -> running` + 进入 `dynamic_execution` 的进度帧（各模式共用）。

        提交（submission）状态机在同一事务内跟进：`validated -> queued -> running`。契约
        `SubmissionTransitions` 要求"静态高危必须在不进入沙箱的情况下被拒"，因此静态与安全检查
        **之前**提交保持 `validated`，通过之后才进入 `queued`；两套状态机各管自己的取值域。
        `email_delivery` 不执行代码，迁移原因如实写投递核验，不假装"进入沙箱执行"。
        """
        if mode == "email_delivery":
            run_reason = "该模式不执行代码：进入投递核验（静态与安全检查不适用）。"
            queued_reason = "进入投递核验队列。"
            running_reason = "获得投递核验槽。"
        else:
            run_reason = "静态与安全检查通过，进入沙箱执行。"
            queued_reason = "静态与安全检查通过，进入评测队列。"
            running_reason = "获得执行槽。"
        moment = self._now()
        with self._engine.begin() as connection:
            store.transition_run(
                connection,
                evaluation_run_id=run_id,
                to_state="running",
                occurred_at=moment,
                reason=run_reason,
                stage="dynamic_execution",
            )
            store.advance_submission_state(
                connection,
                submission_id=submission.submission_id,
                to_state="queued",
                occurred_at=moment,
                reason=queued_reason,
            )
            store.advance_submission_state(
                connection,
                submission_id=submission.submission_id,
                to_state="running",
                occurred_at=moment,
                reason=running_reason,
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="running",
                stage="dynamic_execution",
                occurred_at=moment,
                cases_total=view.cases_total,
                cases_done=0,
                message=message,
            )
            self._enqueue_progress(
                connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
            )

    def _record_evidences(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        evidences: Sequence[CaseEvidence],
        *,
        invocations: int,
    ) -> None:
        """批量/投递证据**逐条**落库并逐条发进度帧（一段证据一行，执行次数另记）。"""
        for done, evidence in enumerate(evidences, start=1):
            self._escalate_case_outcome(
                run_id,
                evidence,
                invocations=invocations,
                evidence_written=done - 1,
            )
            self._record_evidence(submission, run_id, view, evidence, done)

    def _validate_evidence_set(
        self,
        view: PackageView,
        evidences: Sequence[CaseEvidence],
        *,
        source: str,
    ) -> tuple[CaseEvidence, ...]:
        """批量/投递证据与 package 用例集合的一致性（形状不符即内部缺陷，不猜测补齐）。"""
        declared = {case.ordinal: case for case in view.ordered_cases()}
        if len(evidences) != len(declared):
            raise InternalDefectError(
                f"{source}: 证据数 {len(evidences)} 与 package 用例数 {len(declared)} 不一致"
            )
        collected: dict[int, CaseEvidence] = {}
        for evidence in evidences:
            ordinal = evidence.ordinal
            case = declared.get(ordinal)
            if case is None:
                raise InternalDefectError(f"{source}: 出现 package 未声明的用例证据（ordinal {ordinal}）")
            if ordinal in collected:
                raise InternalDefectError(f"{source}: 用例证据 ordinal 重复（{ordinal}）")
            if str(evidence.case_id) != case.case_id:
                raise InternalDefectError(f"{source}: 用例证据与 package 用例不是同一个（ordinal {ordinal}）")
            collected[ordinal] = evidence
        return tuple(collected[ordinal] for ordinal in sorted(collected))

    @contextmanager
    def _runner_failure_scope(self) -> Iterator[None]:
        """把 runner 的异常按**既定语义**翻译成编排层的失败类别（不吞、不改写）。"""
        try:
            yield
        except SandboxUnavailableError as error:
            # 依赖不可用必须**有日志**、不只是有状态（RQ-B-2-99 场景 2-99-D）：沙箱不可用会经
            # `InfrastructureError` 落到运行终态 `failed(infrastructure_error)`（状态），日志这一侧
            # 用统一的依赖故障事件 `runner.sandbox_unavailable` 补上。**不吞异常**：照旧抛 `InfrastructureError`。
            log_dependency_unavailable(
                logger,
                dependency="sandbox",
                error=error,
                stage="dynamic_execution",
            )
            raise InfrastructureError(MESSAGE_SANDBOX_UNAVAILABLE) from error
        except PackageUnavailableError as error:
            log_dependency_unavailable(
                logger,
                dependency="question_package",
                error=error,
                stage="dynamic_execution",
            )
            raise InfrastructureError(MESSAGE_PACKAGE_UNAVAILABLE) from error
        except InternalEvaluationError as error:
            raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error

    def _execute_case(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        case_workspace: Path,
        case: CaseDescriptor,
    ) -> CaseEvidence:
        """过一次闸门、执行一个用例（三个句柄原样来自 package 解析结果，每用例一份工作区）。"""
        run_input = SubmissionRunInput(
            submission_id=submission.submission_id,
            evaluation_run_id=run_id,
            correlation_id=submission.correlation_id,
            workspace=case_workspace,
            files=tuple(submission.files),
            case=case.handle,  # type: ignore[arg-type] - 不透明句柄：编排不解释 package 内部结构
            adapter=view.adapter_handle,  # type: ignore[arg-type] - 同上
            policy=view.policy_handle,  # type: ignore[arg-type] - 同上
        )
        with self._runner_failure_scope(), self._gate.hold():
            return self._runner.run_case(view.handle, run_input)


    def _escalate_case_outcome(
        self,
        run_id: str,
        evidence: CaseEvidence,
        *,
        invocations: int,
        evidence_written: int,
    ) -> None:
        """把**不属于学生成绩**的用例证据升格成运行级终态，而不是记成学生的一次失败。

        两条路径，方向相反但都不产生分数：

        - `security_blocked`（沙箱在**执行期**判定被囚程序违规：seccomp 拒绝、沙箱自有日志报违规）
          ⇒ `rejected + security_blocked`。这是"你不该这么写"，与静态高危阻断同类，**不得**降级成
          `failed`（技术故障）或"某用例 0 分"（RQ-B-2-70 验收 2）。升格前先把违规明细写进
          `b2.security_findings`（`detected_in="runtime"`）——拒绝必须留下可查的原因，否则"评测被拒"
          就只是一句话。拒绝即终止：不再执行后续用例（已经违规的代码不该继续在沙箱里跑）。
        - `infrastructure_error`（fixture 缺失/摘要不符）⇒ `failed`（技术故障）。若按学生失败处理，
          就会把系统问题记成学生扣分；该用例的证据也不写入 `case_evidence`（不留"0 分像学生没做对"
          的痕迹）。
        """
        if evidence.failure_category == "security_blocked":
            self._record_runtime_security_findings(run_id, evidence)
            raise _Blocked(
                reason="security_blocked",
                message=MESSAGE_SANDBOX_VIOLATION,
                invocations=invocations,
                evidence_written=evidence_written,
            )
        if evidence.failure_category == "infrastructure_error":
            raise InfrastructureError(
                MESSAGE_CASE_TECHNICAL_FAILURE,
                invocations=invocations,
                evidence_written=evidence_written,
            )

    def _record_runtime_security_findings(self, run_id: str, evidence: CaseEvidence) -> int:
        """把执行期违规写进 `b2.security_findings`（与终态迁移分开事务：拒绝不可能因为没有明细而消失）。"""
        moment = self._now()
        with self._engine.begin() as connection:
            return store.record_runtime_security_findings(
                connection,
                evaluation_run_id=run_id,
                case_ordinal=evidence.ordinal,
                findings=evidence.sandbox_violations,
                occurred_at=moment,
            )

    def _record_evidence(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        evidence: CaseEvidence,
        done: int,
    ) -> None:
        """逐用例证据与进度帧同事务写入（每一分都能追溯到具体用例）。"""
        moment = self._now()
        award = Decimal(str(evidence.weight)) if evidence.passed else Decimal(0)
        with self._engine.begin() as connection:
            store.record_case_evidence(
                connection,
                evaluation_run_id=run_id,
                evidence=evidence,
                awarded=award,
                occurred_at=moment,
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state="running",
                stage="dynamic_execution",
                occurred_at=moment,
                cases_total=view.cases_total,
                cases_done=done,
                message=(
                    f"用例 {done}/{view.cases_total} 完成："
                    f"{'通过' if evidence.passed else '未通过'}。"
                ),
            )
            self._enqueue_progress(
                connection, submission=submission, run_id=run_id, frame=frame, occurred_at=moment
            )

    def _run_scoring(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        evidence: Sequence[CaseEvidence],
        static: StaticAnalysisResult,
        security: SecurityDecision,
        *,
        mode: str,
    ) -> ScoreBreakdown:
        """阶段 `scoring`：纯确定性评分（无模型、无时间、无随机）。"""
        self._enter_stage(
            submission,
            run_id,
            stage="scoring",
            state="running",
            moment=self._now(),
            message="计算分数。",
            cases_total=view.cases_total,
            cases_done=len(evidence),
        )
        try:
            return score_run(
                cases=view.ordered_cases(),
                evidence=evidence,
                static=static,
                security=security,
                comparison=view.comparison,
                mode=mode,
            )
        except Exception as error:  # 评分缺陷必须失败，不得四舍五入
            raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error

    def _run_reporting(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        view: PackageView,
        static: StaticAnalysisResult,
        security: SecurityDecision,
        evidence: Sequence[CaseEvidence],
        breakdown: ScoreBreakdown,
        *,
        invocations: int,
        execution: ReportExecution,
        security_not_applicable: bool,
        dual: DualTrackScore | None = None,
    ) -> EvaluationOutcome:
        """阶段 `reporting`：组报告 → 与结果**同事务**写入 → 迁 `completed` → 终态帧 → 事件。"""
        self._enter_stage(
            submission,
            run_id,
            stage="reporting",
            state="running",
            moment=self._now(),
            message="生成报告。",
            cases_total=view.cases_total,
            cases_done=len(evidence),
        )
        try:
            report = build_report(
                ReportInputs(
                    evaluation_run_id=run_id,
                    submission_id=submission.submission_id,
                    question_version_id=submission.question_version_id,
                    static=static,
                    security=security,
                    evidence=evidence,
                    breakdown=breakdown,
                    binding=ReportBinding(
                        submission_digest=submission.submission_digest,
                        package_digest=view.package_digest,
                        runner_policy_digest=view.runner_policy_digest,
                        environment_digest=view.environment_digest,
                        question_version_binding=view.question_version_binding,
                        interpreter_version=view.interpreter_version,
                    ),
                    execution=execution,
                    security_not_applicable=security_not_applicable,
                    dual=None if dual is None else dual.as_dict(),
                ),
                generated_at=self._now(),
            )
        except Exception as error:  # 报告不合契约即缺陷，不得对外声称完成
            raise InternalDefectError(MESSAGE_INTERNAL_DEFECT) from error
        digest = str(report["result_digest"])
        moment = self._now()
        try:
            with self._engine.begin() as connection:
                store.transition_run(
                    connection,
                    evaluation_run_id=run_id,
                    to_state="completed",
                    occurred_at=moment,
                    reason="全部用例执行完毕，报告与结果同事务落库。",
                    terminal_reason=None,
                )
                store.advance_submission_state(
                    connection,
                    submission_id=submission.submission_id,
                    to_state="completed",
                    occurred_at=moment,
                    reason="评测完成。",
                )
                # 最终分：双轨时是用例轨与 AI 轨按题目权重合成后的分；否则就是用例轨的分。
                final_score = breakdown.score if dual is None else dual.final_score
                final_max = breakdown.max_score if dual is None else Decimal(100)
                final_pass = breakdown.is_pass if dual is None else dual.is_pass
                store.persist_result(
                    connection,
                    evaluation_run_id=run_id,
                    score=final_score,
                    max_score=final_max,
                    is_pass=final_pass,
                    result_digest=digest,
                    report=report,
                    persisted_at=moment,
                )
                progress.append_frame(
                    connection,
                    evaluation_run_id=run_id,
                    event=EVENT_COMPLETED,
                    state="completed",
                    stage="terminal",
                    occurred_at=moment,
                    cases_total=view.cases_total,
                    cases_done=len(evidence),
                    score=final_score,
                    is_pass=final_pass,
                    message="评测完成。",
                )
                self._enqueue(
                    connection,
                    subject=EVALUATION_COMPLETED,
                    submission=submission,
                    occurred_at=moment,
                    payload={
                        "submission_id": submission.submission_id,
                        "evaluation_run_id": run_id,
                        "question_version_id": submission.question_version_id,
                        "score": float(breakdown.score),
                        # B3 的去标识化统计需要这两个值：没有 `max_score` 分数无法分桶，
                        # 没有 `is_pass` 通过率恒为空（MAIN 对 CHG-B3-0003 的裁决）。
                        "max_score": float(breakdown.max_score),
                        "is_pass": bool(breakdown.is_pass),
                        "result_digest": digest,
                    },
                    deduplication_key=f"{run_id}:completed",
                )
                # 报告**从库里读回**：报告可读必然意味着结果已持久化（同事务）。
                stored = store.read_report(connection, run_id)
        except IntegrityError as error:
            conflict = schema_conflict(error)
            return self._finish_failure(
                submission,
                run_id,
                terminal_reason="internal_error",
                message=MESSAGE_SCHEMA_CONFLICT if conflict else MESSAGE_PERSIST_FAILED,
                invocations=invocations,
                evidence_written=len(evidence),
                cause=str(conflict) if conflict is not None else None,
            )
        except Exception:  # noqa: BLE001 - 结果写入失败 ⇒ 不得对外声称报告完成
            return self._finish_failure(
                submission,
                run_id,
                terminal_reason="internal_error",
                message=MESSAGE_PERSIST_FAILED,
                invocations=invocations,
                evidence_written=len(evidence),
            )
        return EvaluationOutcome(
            evaluation_run_id=run_id,
            state="completed",
            stage="terminal",
            terminal_reason=None,
            score=breakdown.score,
            is_pass=breakdown.is_pass,
            result_digest=digest,
            report=stored,
            runner_invocations=invocations,
            case_evidence_written=len(evidence),
        )

    # --- 终态落地 ---------------------------------------------------------------------

    def _finish_failure(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        *,
        terminal_reason: str,
        message: str,
        invocations: int,
        evidence_written: int,
        cause: str | None = None,
    ) -> EvaluationOutcome:
        """把运行落到 `failed`（技术原因）并写出 `failed` 终态帧 + `evaluation.failed` 事件。

        提交侧只在**已经进入 `running`** 时迁到 `failed`（契约冻结表里 `failed` 只能从 `running`
        到达——"技术失败以执行被尝试过为前提"）。运行前的技术失败（取包/工作区/未检查）不写提交
        状态：契约没有 `validated -> failed` 这条迁移，**不为了好看而编造一条**；此时提交的真实
        状态就是"已校验但未评测"，由运行终态与 SSE 帧表达。
        """
        moment = self._now()
        with self._engine.begin() as connection:
            store.transition_run(
                connection,
                evaluation_run_id=run_id,
                to_state="failed",
                occurred_at=moment,
                reason=message,
                terminal_reason=terminal_reason,
            )
            store.advance_submission_state(
                connection,
                submission_id=submission.submission_id,
                to_state="failed",
                occurred_at=moment,
                reason=terminal_reason,
            )
            progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_FAILED,
                state="failed",
                stage="terminal",
                occurred_at=moment,
                terminal_reason=terminal_reason,
                message=message,
            )
            self._enqueue(
                connection,
                subject=EVALUATION_FAILED,
                submission=submission,
                occurred_at=moment,
                payload={
                    "submission_id": submission.submission_id,
                    "evaluation_run_id": run_id,
                    "question_version_id": submission.question_version_id,
                    "stage": "terminal",
                    "failure_category": terminal_reason,
                    "terminal_reason": terminal_reason,
                },
                deduplication_key=f"{run_id}:failed",
            )
        return EvaluationOutcome(
            evaluation_run_id=run_id,
            state="failed",
            stage="terminal",
            terminal_reason=terminal_reason,
            score=None,
            is_pass=None,
            result_digest=None,
            report=None,
            runner_invocations=invocations,
            case_evidence_written=evidence_written,
            message=message if cause is None else f"{message}（{cause}）",
        )

    def _finish_rejected(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        *,
        reason: str,
        message: str,
        invocations: int = 0,
        evidence_written: int = 0,
    ) -> EvaluationOutcome:
        """把运行落到 `rejected`（静态阻断/安全阻断/执行期沙箱违规）并写出 `rejected` 终态帧。

        `rejected` **没有领域事件**：拒绝只对提交会话有意义，经 SSE 终态帧送达。

        提交侧同事务迁 `rejected`：静态/安全阻断发生在进入沙箱之前（`validated -> rejected`），
        执行期沙箱违规发生在执行之中（`running -> rejected`）——两条路径都是契约
        `SubmissionTransitions` 明文允许的形态。

        `invocations`/`evidence_written` 如实传递（执行期拒绝时可能已经有用例跑完并落库）；
        两者都**不构成分数**：`score`/`is_pass`/`report` 恒为 `None`。
        """
        moment = self._now()
        with self._engine.begin() as connection:
            store.transition_run(
                connection,
                evaluation_run_id=run_id,
                to_state="rejected",
                occurred_at=moment,
                reason=message,
                terminal_reason=reason,
            )
            store.advance_submission_state(
                connection,
                submission_id=submission.submission_id,
                to_state="rejected",
                occurred_at=moment,
                reason=reason,
            )
            progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_REJECTED,
                state="rejected",
                stage="terminal",
                occurred_at=moment,
                terminal_reason=reason,
                message=message,
            )
        return EvaluationOutcome(
            evaluation_run_id=run_id,
            state="rejected",
            stage="terminal",
            terminal_reason=reason,
            score=None,
            is_pass=None,
            result_digest=None,
            report=None,
            runner_invocations=invocations,
            case_evidence_written=evidence_written,
            message=message,
        )

    # --- 内部工具 ---------------------------------------------------------------------

    def _enter_stage(
        self,
        submission: SubmissionEnvelope,
        run_id: str,
        *,
        stage: str,
        state: str,
        moment: datetime,
        message: str,
        cases_total: int | None = None,
        cases_done: int | None = None,
        emit_event: bool = True,
    ) -> ProgressFrame:
        """进入一个阶段：推进运行阶段 + 写一帧（+ 可选入队 `progress` 事件，同一事务）。

        `emit_event=False` 用于 `started` **之前**的阶段（`queued`/`fetching_package`）：契约要求
        同一次运行的领域事件顺序是 `started -> progress -> completed|failed`，那两帧只走 SSE 通道。
        """
        with self._engine.begin() as connection:
            store.advance_stage(
                connection, evaluation_run_id=run_id, stage=stage, occurred_at=moment
            )
            frame = progress.append_frame(
                connection,
                evaluation_run_id=run_id,
                event=EVENT_PROGRESS,
                state=state,
                stage=stage,
                occurred_at=moment,
                cases_total=cases_total,
                cases_done=cases_done,
                message=message,
            )
            if emit_event:
                self._enqueue_progress(
                    connection,
                    submission=submission,
                    run_id=run_id,
                    frame=frame,
                    occurred_at=moment,
                )
        return frame

    def _read_sources(self, workspace: Path, files: Sequence[EnvelopeFile]) -> dict[str, str]:
        """读取待判定源码文本（有界读取；只读包络已声明的路径）。"""
        sources: dict[str, str] = {}
        for item in files:
            path = Path(workspace) / item.path
            if not path.is_file():
                raise InfrastructureError(f"工作区缺少已声明文件：{item.path}")
            if path.stat().st_size > SOURCE_READ_LIMIT:
                raise InfrastructureError(f"待判定文件超过读取上限：{item.path}")
            sources[item.path] = path.read_text(encoding="utf-8", errors="replace")
        return sources

    def _enqueue_progress(
        self,
        connection: Connection,
        *,
        submission: SubmissionEnvelope,
        run_id: str,
        frame: ProgressFrame,
        occurred_at: datetime,
    ) -> None:
        """为一帧进度入队 `evaluation.progress`（payload 只有标识、阶段与计数）。"""
        payload: dict[str, object] = {
            "evaluation_run_id": run_id,
            "stage": frame.stage,
            "sequence": frame.sequence,
        }
        if frame.cases_total is not None:
            payload["cases_total"] = frame.cases_total
        if frame.cases_done is not None:
            payload["cases_done"] = frame.cases_done
        self._enqueue(
            connection,
            subject=EVALUATION_PROGRESS,
            submission=submission,
            occurred_at=occurred_at,
            payload=payload,
            deduplication_key=f"{run_id}:progress:{frame.sequence}",
        )

    def _enqueue(
        self,
        connection: Connection,
        *,
        subject: str,
        submission: SubmissionEnvelope,
        occurred_at: datetime,
        payload: Mapping[str, object],
        deduplication_key: str,
    ) -> None:
        """outbox 先写后发（与业务变更同事务）；payload 只含标识、计数、分数与摘要。

        `event_id` 是 **UUID v4**（MAIN 对 CHG-0001 的判定：契约优先）。

        这里原本用 `uuid5(NAMESPACE_URL, f"b2-evaluation:{deduplication_key}")` 做确定性派生，
        理由是"同一运行重放得到同一标识"。那条理由不成立：重放幂等**已经**由 outbox 的
        `(subject, deduplication_key)` 唯一索引与 `Nats-Msg-Id` 去重窗口承担，v5 只是让
        "事件唯一标识"这一语义与 `MAIN/docs/api/identifiers.md`（平台标识统一 v4）相冲突，
        并给消费方留下"同一 event_id 可能是两次不同投递"的歧义。裁定见
        `MAIN/docs/contracts/changes/CHG-0001-event-id-uuid-version.md`。
        """
        event = build_event(
            subject=subject,
            payload=payload,
            correlation_id=submission.correlation_id,
            causation_id=None,
            occurred_at=occurred_at,
            event_id=str(uuid.uuid4()),
        )
        enqueue(connection, event, deduplication_key=deduplication_key, enqueued_at=occurred_at)


def _case_summary(evidences: Sequence[CaseEvidence]) -> str:
    """确定性轨的摘要：通过数 + 逐例结论（序号/通过与否/失败分类）。

    刻意**不含**用例输入、期望输出与实际输出：那些是受保护内容，一旦进 prompt 就等于送进
    第三方模型。失败分类是契约里的公开词表，够模型理解"错在哪一类"。
    """
    total = len(evidences)
    passed = sum(1 for item in evidences if item.passed)
    lines = [f"- 用例 {item.ordinal + 1}：{'通过' if item.passed else '未通过'}"
             + ("" if item.passed or not item.failure_category else f"（{item.failure_category}）")
             for item in sorted(evidences, key=lambda item: item.ordinal)]
    head = f"通过 {passed}/{total} 个用例。"
    return head + ("\n" + "\n".join(lines) if lines else "")
