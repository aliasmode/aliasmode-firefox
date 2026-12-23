// zoom.mjs <stock firefox> <our firefox> <out dir>: the window after Window > Zoom with each kind of Dock
import { execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
const [stock, ours, out] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let last = null;
const PAGE = `<title>zoom</title><h1>zoom</h1><script>
let old = ""; const m = () => { const v = JSON.stringify({ outer: [outerWidth, outerHeight], inner: [innerWidth, innerHeight], at: [screenX, screenY],
  screen: [screen.width, screen.height], avail: [screen.availWidth, screen.availHeight, screen.availLeft, screen.availTop] });
  if (v !== old) { old = v; fetch("/log", { method: "POST", body: v }); } }; m(); setInterval(m, 200);</script>`;
const server = createServer((q, r) => {
  if (q.url === "/log") { let b = ""; q.on("data", (d) => b += d); q.on("end", () => { last = JSON.parse(b); r.end(); }); return; }
  r.writeHead(200, { "content-type": "text/html" }); r.end(q.url === "/" ? PAGE : "");
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const url = `http://127.0.0.1:${server.address().port}/`;
const run = (cmd, ...a) => { try { return execFileSync(cmd, a, { encoding: "utf8", timeout: 20000 }).trim(); } catch (e) { return `ERR ${String(e.stderr || e.message).slice(0, 200)}`; } };
const display = run("osascript", "-e", 'tell application "Finder" to get bounds of window of desktop');
console.log("display", display);
const docks = { normal: [64, false], small: [16, false], hidden: [64, true] };
const mac = (w, h) => ({ "navigator.platform": "MacIntel", "screen.width": w, "screen.height": h, "screen.availWidth": w, "screen.availHeight": h - 76,
  "window.outerWidth": 1200, "window.outerHeight": 780, "window.screenX": 60, "window.screenY": 60 });
const [, , W, H] = display.split(",").map((s) => parseInt(s, 10));
const cases = [["stock", stock, null], ["ours same screen", ours, mac(W, H)], ["ours smaller screen", ours, mac(1440, 900)], ["ours larger screen", ours, mac(2560, 1440)]];
const results = {};
for (const [dock, [size, hide]] of Object.entries(docks)) {
  run("defaults", "write", "com.apple.dock", "tilesize", "-int", String(size));
  run("defaults", "write", "com.apple.dock", "autohide", "-bool", String(hide));
  run("killall", "Dock"); await wait(4000);
  const visible = run("osascript", "-l", "JavaScript", "-e", 'ObjC.import("AppKit"); const f = $.NSScreen.mainScreen.visibleFrame; [f.origin.x, f.origin.y, f.size.width, f.size.height].join(",")');
  for (const [name, exe, config] of cases) {
    last = null;
    const profile = mkdtempSync(join(tmpdir(), "zoom-"));
    writeFileSync(join(profile, "user.js"), 'user_pref("browser.shell.checkDefaultBrowser", false); user_pref("browser.aboutwelcome.enabled", false); user_pref("datareporting.policy.dataSubmissionEnabled", false); user_pref("termsofuse.bypassNotification", true); user_pref("browser.startup.homepage_override.mstone", "ignore"); user_pref("app.update.disabledForTesting", true);\n');
    const child = spawn(exe, ["-no-remote", "-profile", profile, url], { stdio: "ignore", env: { ...process.env, ...(config ? { CAMOU_CONFIG_1: JSON.stringify(config) } : {}) } });
    for (let i = 0; i < 120 && !last; i++) await wait(500);
    await wait(4000);
    const first = last;
    const zoom = () => run("osascript", "-e", `tell application "System Events" to tell (first process whose unix id is ${child.pid})`, "-e", "set frontmost to true", "-e", "delay 0.5",
      "-e", 'click menu item "Zoom" of menu 1 of menu bar item "Window" of menu bar 1', "-e", "end tell");
    const answer = zoom(); await wait(3000); const zoomed = last;
    if (dock !== "normal" || name !== "stock") run("screencapture", "-x", join(out, `${dock}-${name.replaceAll(" ", "-")}.png`));
    const answer2 = zoom(); await wait(3000); const back = last;
    results[`${dock} / ${name}`] = { visible, first, zoomed, back, answer, answer2 };
    const s = (v) => v ? `${v.outer.join("x")} at ${v.at.join(",")} inner ${v.inner.join("x")}` : "none";
    console.log(`${dock} (${visible}) / ${name}: screen ${last?.screen.join("x")} avail ${last?.avail.join(",")}\n   first  ${s(first)}\n   zoomed ${s(zoomed)}\n   back   ${s(back)}${answer.startsWith("ERR") ? "\n   " + answer : ""}`);
    child.kill("SIGTERM"); await wait(2500); child.kill("SIGKILL");
  }
}
writeFileSync(join(out, "results.json"), JSON.stringify(results, null, 1));
server.close(); process.exit(0);
