// Retired: needs the hosted demo, which has been closed. Kept for reference.
// Rehearsal of the showcase demo script (not included in this repository) against the live demo, in headless Chrome: saves a
// PDF of each demo report (the offline backup), then runs every beat, timed, with a screenshot of
// what the audience sees. It uploads clips 01 and 02 like the live demo does.
//   DT_USER=<name> DT_PW="$(cat <password file>)" node scripts/rehearse_demo.mjs <demo url> <out dir> <pack dir>
// The password is read from the environment and never printed. Run the demo check first, so the
// seven reports exist; their ids come from the files' fingerprints, so they never change.
import { spawn } from "node:child_process";
import { writeFileSync, rmSync } from "node:fs";
import { mkdirSync } from "node:fs";
const [, , base, out, pack] = process.argv;
mkdirSync(`${out}/pdf`, { recursive: true });
rmSync(`${out}/profile`, { recursive: true, force: true });
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ["--headless=new", "--remote-debugging-port=9335", `--user-data-dir=${out}/profile`, "--window-size=1440,900", "about:blank"]);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, id = 0; const pending = new Map();
for (let i = 0; i < 50 && !ws; i++) {
  try { const t = (await (await fetch("http://127.0.0.1:9335/json/list")).json()).find((x) => x.type === "page"); ws = new WebSocket(t.webSocketDebuggerUrl); }
  catch { await sleep(200); }
}
await new Promise((r) => ws.addEventListener("open", r));
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } });
const send = (method, params = {}) => new Promise((r) => { const n = ++id; pending.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
const js = async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const shot = async (name) => writeFileSync(`${out}/${name}.png`, Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const waitLoad = async () => { for (let i = 0; i < 200; i++) { if (await js("document.readyState") === "complete") return; await sleep(50); } };
const go = async (path) => { const t = Date.now(); await send("Page.navigate", { url: base + path }); await sleep(150); await waitLoad();
  await js("Promise.all([...document.images].map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; })))"); return (Date.now() - t) / 1000; };
const log = (beat, what, secs) => console.log(`${beat.padEnd(6)} ${what.padEnd(58)} ${secs === undefined ? "" : secs.toFixed(1) + " s"}`);
await send("Page.enable"); await send("Runtime.enable"); await send("DOM.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "dark" }] });

let t = await go("/"); log("prep", "sign-in page", t);
await js(`document.getElementById('u').value=${JSON.stringify(process.env.DT_USER || "")}; document.getElementById('p').value=${JSON.stringify(process.env.DT_PW || "")}; document.querySelector('form').submit(); true`);
await sleep(300); await waitLoad();
log("prep", "signed in: " + await js("document.title"));

// Checklist step 4: a PDF of each report, with the folded tables opened, as the offline backup.
const reports = { "01": "05cab4531eb6", "02": "fe333d3eac4d", "03": "3d66fc2faa23", "04": "5260d2eafad0",
                  "05": "9daef4114db4", "06": "68b1efb39a61", "07": "fa8314098f25" };
for (const [n, rid] of Object.entries(reports)) {
  t = await go(`/report/${rid}`);
  await js("document.querySelectorAll('details.fold').forEach(d => d.open = true); true");
  const pdf = await send("Page.printToPDF", { printBackground: true, preferCSSPageSize: false });
  writeFileSync(`${out}/pdf/report-${n}.pdf`, Buffer.from(pdf.result.data, "base64"));
  log("step 4", `PDF of report ${n}`, t);
}

// The beats.
t = await go("/"); log("0:00", "dashboard", t); await shot("beat-0000-dashboard");
const doc = await send("DOM.getDocument");
const node = await send("DOM.querySelector", { nodeId: doc.result.root.nodeId, selector: "#media" });
await send("DOM.setFileInputFiles", { nodeId: node.result.nodeId, files: [`${pack}/01-real-face.mp4`] });
await js("document.getElementById('media').dispatchEvent(new Event('change')); document.getElementById('case_id').value='SHOWCASE-01'; true");
await shot("beat-0010-file-chosen");
let t0 = Date.now(); await js("document.getElementById('upload-form').requestSubmit(); true");
let progressShot = false;
for (let i = 0; i < 600; i++) {
  await sleep(250);
  const href = await js("location.href");
  if (href && href.includes("/report/")) break;
  if (!progressShot && (Date.now() - t0) > 2500) { await shot("beat-0015-progress"); progressShot = true; }
}
await waitLoad(); log("0:10", "upload 01 live, until its report shows", (Date.now() - t0) / 1000); await shot("beat-0035-report-01");
await js("document.getElementById('frames') && document.getElementById('frames').scrollIntoView(); true"); await sleep(400); await shot("beat-0050-frames-01");

t = await go("/"); 
const node2 = await send("DOM.querySelector", { nodeId: (await send("DOM.getDocument")).result.root.nodeId, selector: "#media" });
await send("DOM.setFileInputFiles", { nodeId: node2.result.nodeId, files: [`${pack}/02-fake-face.mp4`] });
await js("document.getElementById('media').dispatchEvent(new Event('change')); document.getElementById('case_id').value='SHOWCASE-02'; true");
t0 = Date.now(); await js("document.getElementById('upload-form').requestSubmit(); true");
for (let i = 0; i < 600; i++) { await sleep(250); const href = await js("location.href"); if (href && href.includes("/report/")) break; }
await waitLoad(); log("1:00", "upload 02 live, until its report shows", (Date.now() - t0) / 1000); await shot("beat-0120-report-02");

t = await go(`/compare?r=${reports["01"]}&r=${reports["03"]}`); log("1:30", "Compare 01 and 03", t); await shot("beat-0130-compare");
await js("window.scrollTo(0, 560); true"); await sleep(300); await shot("beat-0135-compare-sides");
t = await go(`/report/${reports["05"]}`); log("1:55", "report 05 (real voice)", t); await shot("beat-0155-report-05");
t = await go(`/report/${reports["06"]}`); log("1:55", "report 06 (synthetic voice)", t); await shot("beat-0200-report-06");
t = await go(`/report/${reports["07"]}`); log("2:15", "report 07 (room echo)", t); await shot("beat-0215-report-07");
await js("[...document.querySelectorAll('h3')].find(h => h.textContent === 'What this means').scrollIntoView(); window.scrollBy(0, -80); true"); await sleep(300); await shot("beat-0220-warning-07");
t = await go(`/report/${reports["07"]}/audit`); log("2:35", "audit log of 07", t); await shot("beat-0235-audit");
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
t = await go(`/report/${reports["07"]}`); log("2:50", "phone: report 07", t); await shot("beat-0250-phone");
await js("document.querySelector('[data-theme-toggle]').click(); true"); await sleep(300);
log("2:50", "phone: theme after tap = " + await js("document.documentElement.dataset.theme")); await shot("beat-0255-phone-light");
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
t = await go(`/report/${reports["04"]}`); log("extra", "report 04 (low light), if time", t);
chrome.kill();
await sleep(500);
rmSync(`${out}/profile`, { recursive: true, force: true });  // holds the session cookie
process.exit(0);
