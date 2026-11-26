// Browser end-to-end test of the upload page and app.js, in a real headless Chrome over
// the DevTools protocol (no extra packages): sign in, attach a file, submit, watch the live
// steps, land on the report. Start the service first (README), with a user "analyst" whose
// password is "demo-pass" and DEEPTRACE_COOKIE_SECURE=0, then:
//   node tests/browser_e2e.mjs http://localhost:8000 /path/to/clip.mp4 /tmp/e2e-out
// CHROME overrides the browser path. Screenshots go to the output directory.
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
const [, , base, file, outDir] = process.argv;
const chrome = spawn(process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ["--headless=new", "--remote-debugging-port=9333", `--user-data-dir=${outDir}/profile`, "--window-size=1200,1100", "about:blank"]);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, id = 0; const pending = new Map();
for (let i = 0; i < 50 && !ws; i++) {
  try {
    const t = (await (await fetch("http://127.0.0.1:9333/json/list")).json()).find((x) => x.type === "page");
    ws = new WebSocket(t.webSocketDebuggerUrl);
  } catch { await sleep(200); }
}
await new Promise((r) => ws.addEventListener("open", r));
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } });
const send = (method, params = {}) => new Promise((r) => { const n = ++id; pending.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
const js = async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const shot = async (name) => writeFileSync(`${outDir}/${name}.png`, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
await send("Page.enable"); await send("Runtime.enable"); await send("DOM.enable");
await send("Page.navigate", { url: base + "/" }); await sleep(1500);
await js(`document.getElementById('u').value='analyst'; document.getElementById('p').value='demo-pass'; document.querySelector('form').submit(); true`);
await sleep(2000);
console.log("after sign-in:", await js("document.title"));
const doc = await send("DOM.getDocument");
const node = await send("DOM.querySelector", { nodeId: doc.result.root.nodeId, selector: "#media" });
await send("DOM.setFileInputFiles", { nodeId: node.result.nodeId, files: [file] });
await js(`document.getElementById('media').dispatchEvent(new Event('change')); document.getElementById('case_id').value='E2E-001'; true`);
console.log("file info shown:", await js("document.getElementById('file-info').textContent"));
await js("document.getElementById('upload-form').requestSubmit(); true");
let seenSteps = new Set(), shotTaken = false;
for (let i = 0; i < 360; i++) {
  await sleep(500);
  const href = await js("location.href");
  if (href && href.includes("/report/")) { console.log("redirected to:", href.replace(base, "")); break; }
  const done = await js("Array.from(document.querySelectorAll('#progress li.done')).map(l => l.dataset.step).join(',')");
  if (done) done.split(",").forEach((s) => seenSteps.add(s));
  if (!shotTaken && done && done.includes("working_copy")) { await shot("progress-live"); shotTaken = true; }
  const err = await js("(document.getElementById('progress-error')||{}).hidden === false ? document.getElementById('progress-error').textContent : ''");
  if (err) { console.log("ERROR shown:", err); break; }
}
console.log("steps seen live:", [...seenSteps].join(" > "));
await sleep(1500);
console.log("report shows:", await js("['TIER 1','E2E-001','Where in the file','Result based on'].filter(t => document.body.innerText.toUpperCase().includes(t.toUpperCase())).join(' | ')"));
await shot("report-live");
ws.close(); chrome.kill();
