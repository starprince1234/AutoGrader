/**
 * B1 验收取证：headless Edge + CDP，按场景清单逐张截图。
 *
 * 用法：node b1_acceptance_shots.mjs <scenario-json> [--only id1,id2]
 *
 * 场景 DSL：
 *   { "id": "1-10-01", "as": "admin"|"student", "url": "/admin/users",
 *     "steps": [ {"waitFor": "[data-testid=x]"}, {"click": "..."}, {"type": {"sel": "...", "text": "..."}},
 *                {"select": {"sel": "...", "value": "..."}}, {"file": {"sel": "...", "path": "..."}},
 *                {"eval": "js"}, {"sleep": 300}, {"press": "Enter"} ],
 *     "shot": "b1-1-10-01.png", "fullPage": false }
 *
 * 全部动作都在页面上下文里用原生事件完成（不注入 token）：登录走登录表单本身。
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const BASE = "https://www.91idc.me";
const CREDS = {
  admin: { username: "admin", password: "yojAyGbCfeMMkOErnB4gRi7Pcf4Oe5XO" },
  student: { username: "testuser", password: "llbJyBqwSOlGFfyI6B8_U8keyTnBWcUo" },
};

const args = process.argv.slice(2);
const specPath = args[0];
const only = (() => {
  const i = args.indexOf("--only");
  return i >= 0 && args[i + 1] ? new Set(args[i + 1].split(",")) : null;
})();
const onlyRole = (() => {
  const i = args.indexOf("--role");
  return i >= 0 && args[i + 1] ? args[i + 1] : null;
})();

const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
const outDir = spec.outDir;
fs.mkdirSync(outDir, { recursive: true });

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function cdpConnect(port) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      const page = list.find((t) => t.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {
      /* not up yet */
    }
    await sleep(250);
  }
  throw new Error("CDP did not come up");
}

function makeClient(wsUrl) {
  const ws = new WebSocket(wsUrl);
  let nextId = 0;
  const pending = new Map();
  const events = [];
  const ready = new Promise((resolve) => {
    ws.onopen = resolve;
  });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      pending.get(msg.id)(msg);
      pending.delete(msg.id);
    } else if (msg.method) {
      events.push(msg);
    }
  };
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      const id = ++nextId;
      pending.set(id, resolve);
      ws.send(JSON.stringify({ id, method, params }));
    });
  return { ws, send, events, ready };
}

const HELPERS = `
window.__b1 = {
  q(sel) { return document.querySelector(sel); },
  setValue(sel, value, kind) {
    const el = document.querySelector(sel);
    if (!el) return "NO_ELEMENT:" + sel;
    const proto = kind === "select" ? HTMLSelectElement.prototype : kind === "textarea" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
    setter.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return "OK";
  },
  click(sel) {
    const el = document.querySelector(sel);
    if (!el) return "NO_ELEMENT:" + sel;
    el.scrollIntoView({ block: "center" });
    el.click();
    return "OK";
  },
  clickText(text, sel) {
    const nodes = [...document.querySelectorAll(sel || "button, a, [role=button]")];
    const hit = nodes.find((n) => (n.textContent || "").trim().includes(text));
    if (!hit) return "NO_TEXT:" + text;
    hit.scrollIntoView({ block: "center" });
    hit.click();
    return "OK";
  },
  text(sel) {
    const el = document.querySelector(sel);
    return el ? (el.textContent || "").trim().slice(0, 400) : "NO_ELEMENT:" + sel;
  },
  count(sel) { return document.querySelectorAll(sel).length; }
};
"OK";
`;

async function evaluate(client, expression) {
  const res = await client.send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.result?.exceptionDetails) {
    throw new Error(
      `eval failed: ${JSON.stringify(res.result.exceptionDetails).slice(0, 300)}`,
    );
  }
  return res.result?.result?.value;
}

async function waitFor(client, selector, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const found = await evaluate(client, `!!document.querySelector(${JSON.stringify(selector)})`);
    if (found) return;
    await sleep(200);
  }
  const href = await evaluate(client, "location.href");
  const dump = await evaluate(client, "document.body ? document.body.innerText.slice(0,300) : ''");
  throw new Error(`waitFor timeout: ${selector} | page text: ${String(dump).slice(0, 250)}`);
}

async function screenshot(client, file, fullPage) {
  let params = { format: "png", captureBeyondViewport: !!fullPage };
  if (fullPage) {
    const metrics = await client.send("Page.getLayoutMetrics");
    const size = metrics.result.cssContentSize;
    params = {
      ...params,
      clip: { x: 0, y: 0, width: size.width, height: Math.min(size.height, 4000), scale: 1 },
    };
  }
  const shot = await client.send("Page.captureScreenshot", params);
  if (!shot.result?.data) throw new Error("screenshot failed");
  const target = path.join(outDir, file);
  fs.writeFileSync(target, Buffer.from(shot.result.data, "base64"));
  return target;
}

async function login(client, role) {
  const creds = CREDS[role];
  await client.send("Page.navigate", { url: `${BASE}/app/login` });
  // 未登录时 /app/login 会先渲染门户骨架，登录表单要等水合完成才出现；
  // 已登录时同一个入口直接显示「已登录：<user>」。
  await waitUntil(
    client,
    "!!document.querySelector('#login-username') || /已登录：/.test(document.body.innerText)",
    30000,
    "login-or-signed-in",
  );
  const hasForm = await evaluate(client, "!!document.querySelector('#login-username')");
  if (!hasForm) {
    const signedInAs = await evaluate(
      client,
      "(document.body.innerText.match(/已登录：([^\\s·]+)/) || [])[1] || ''",
    );
    if (signedInAs === creds.username) return;
    await evaluate(client, "window.__b1.clickText('退出登录')");
    await sleep(1500);
    await client.send("Page.navigate", { url: `${BASE}/app/login` });
    await waitFor(client, "#login-username", 25000);
  }
  await sleep(400);
  await evaluate(client, `window.__b1.setValue("#login-username", ${JSON.stringify(creds.username)})`);
  await evaluate(client, `window.__b1.setValue("#login-password", ${JSON.stringify(creds.password)})`);
  await evaluate(client, `window.__b1.click('[data-testid="login-submit"]')`);
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    const url = await evaluate(client, "location.pathname");
    if (url && url !== "/app/login") {
      // 访问令牌只存在内存里，所以**不整页刷新**：后续所有场景都用客户端导航，
      // 令牌始终有效；刷新一次反而会回到匿名态（refresh cookie 不参与这次会话）。
      await waitUntil(client, "document.body.innerText.includes('退出')", 20000, "signed-in shell");
      return;
    }
    await sleep(300);
  }
  const body = await evaluate(client, "document.body.innerText.slice(0,300)");
  throw new Error(`login did not leave /app/login: ${body}`);
}

async function waitUntil(client, expression, timeoutMs = 15000, label = "condition") {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await evaluate(client, expression)) return;
    await sleep(200);
  }
  const href = await evaluate(client, "location.href");
  const body = await evaluate(client, "document.body ? document.body.innerText.slice(0,220) : ''");
  throw new Error(`waitUntil(${label}) timeout | href=${href} | text=${String(body).slice(0, 160)}`);
}

/** 客户端导航：保住内存里的访问令牌，只让路由切页。 */
async function navigateClient(client, path) {
  await evaluate(
    client,
    `(() => { history.pushState({}, "", ${JSON.stringify(path)});
      window.dispatchEvent(new PopStateEvent("popstate", { state: {} })); return "OK"; })()`,
  );
  await sleep(350);
  const href = await evaluate(client, "location.pathname");
  if (href !== path) {
    await client.send("Page.navigate", { url: BASE + path });
  }
}

async function runScenario(client, scenario) {
  const results = { id: scenario.id, shot: null, errors: [] };
  for (const step of scenario.steps ?? []) {
    try {
      if (step.waitFor) await waitFor(client, step.waitFor, step.timeout ?? 15000);
      else if (step.waitUntil)
        await waitUntil(client, step.waitUntil, step.timeout ?? 15000, step.waitUntil.slice(0, 40));
      else if (step.click) await evaluate(client, `window.__b1.click(${JSON.stringify(step.click)})`);
      else if (step.clickText)
        await evaluate(
          client,
          `window.__b1.clickText(${JSON.stringify(step.clickText)}, ${JSON.stringify(step.within || "")})`,
        );
      else if (step.input) {
        await evaluate(
          client,
          `(() => { const el = document.querySelector(${JSON.stringify(step.input.sel)});
            if (!el) return "NO_ELEMENT"; el.focus(); el.select && el.select(); return "OK"; })()`,
        );
        await client.send("Input.insertText", { text: step.input.text });
      }      else if (step.type)
        await evaluate(
          client,
          `window.__b1.setValue(${JSON.stringify(step.type.sel)}, ${JSON.stringify(step.type.text)}, "input")`,
        );
      else if (step.select)
        await evaluate(
          client,
          `window.__b1.setValue(${JSON.stringify(step.select.sel)}, ${JSON.stringify(step.select.value)}, "select")`,
        );
      else if (step.file) {
        const doc = await client.send("DOM.getDocument", { depth: -1 });
        const node = await client.send("DOM.querySelector", {
          nodeId: doc.result.root.nodeId,
          selector: step.file.sel,
        });
        if (!node.result?.nodeId) throw new Error(`file input not found: ${step.file.sel}`);
        await client.send("DOM.setFileInputFiles", {
          files: [step.file.path],
          nodeId: node.result.nodeId,
        });
      } else if (step.press) {
        await evaluate(
          client,
          `(() => { const el = document.activeElement || document.body;
            el.dispatchEvent(new KeyboardEvent("keydown", { key: ${JSON.stringify(step.press)}, bubbles: true }));
            return "OK"; })()`,
        );
      } else if (step.eval) {
        const value = await evaluate(client, step.eval);
        if (step.log) console.log('EVAL', scenario.id, String(value).slice(0, 1200));
      }
      else if (step.sleep) await sleep(step.sleep);
    } catch (error) {
      results.errors.push(`${JSON.stringify(step).slice(0, 90)} -> ${error.message}`);
      if (!scenario.continueOnError) return results;
    }
  }
  if (scenario.shot) {
    await sleep(scenario.settle ?? 600);
    results.shot = await screenshot(client, scenario.shot, scenario.fullPage);
  }
  return results;
}

async function main() {
  const summary = [];
  for (const [role, scenarios] of Object.entries(spec.roles)) {
    if (onlyRole && role !== onlyRole) continue;
    const list = scenarios.filter((s) => !only || only.has(s.id));
    if (list.length === 0) continue;
    const port = 9400 + Math.floor(Math.random() * 400);
    const profile = path.join(process.env.TEMP, `b1-accept-${role}`);
    const child = spawn(
      EDGE,
      [
        "--headless=new",
        `--remote-debugging-port=${port}`,
        `--user-data-dir=${profile}`,
        "--window-size=1440,1000",
        "--force-device-scale-factor=2",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "about:blank",
      ],
      { stdio: "ignore", detached: false },
    );
    try {
      const wsUrl = await cdpConnect(port);
      const client = makeClient(wsUrl);
      await client.ready;
      await client.send("Page.enable");
      await client.send("Runtime.enable");
      await client.send("DOM.enable");
      const downloadDir = spec.downloadDir || path.join(process.env.TEMP, "b1-accept-downloads");
      fs.mkdirSync(downloadDir, { recursive: true });
      await client.send("Browser.setDownloadBehavior", {
        behavior: "allow",
        downloadPath: downloadDir,
        eventsEnabled: true,
      });
      await client.send("Network.enable");
      await client.send("Emulation.setDeviceMetricsOverride", {
        width: 1440,
        height: 1000,
        deviceScaleFactor: 2,
        mobile: false,
      });
      await client.send("Page.addScriptToEvaluateOnNewDocument", {
        source: `${HELPERS}\n(() => { const s = document.createElement("style"); s.textContent = "*{animation-duration:0s !important; transition-duration:0s !important; caret-color: transparent !important;}"; document.documentElement.appendChild(s); })();`,
      });
      await login(client, role);
      for (const scenario of list) {
        if (scenario.url && !scenario.noNavigate) {
          if (scenario.hardNavigate) {
            await client.send("Page.navigate", { url: BASE + scenario.url });
            await sleep(scenario.loadWait ?? 1800);
            await waitUntil(client, "document.body.innerText.includes('退出')", 20000, "session restore");
          } else {
            await navigateClient(client, scenario.url);
          }
          await sleep(scenario.loadWait ?? 700);
        }
        const apiCalls = client.events
          .filter((e) => e.method === "Network.requestWillBeSent")
          .map((e) => e.params?.request?.url)
          .filter((u) => typeof u === "string" && u.includes("/api/v1/"));
        fs.writeFileSync(
          path.join(outDir, `network-${scenario.id}.json`),
          JSON.stringify([...new Set(apiCalls)], null, 2),
          "utf8",
        );        const result = await runScenario(client, scenario);
        summary.push({ role, ...result });
        console.log(
          `${result.errors.length ? "FAIL" : "OK  "} ${scenario.id} ${result.shot ?? ""} ${
            result.errors.length ? JSON.stringify(result.errors) : ""
          }`,
        );
      }
      client.ws.close();
    } finally {
      child.kill();
    }
  }
  fs.writeFileSync(path.join(outDir, "run-summary.json"), JSON.stringify(summary, null, 2), "utf8");
}

main().catch((error) => {
  console.error("FATAL", error.message);
  process.exit(1);
});
