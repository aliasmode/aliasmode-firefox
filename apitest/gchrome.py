# gchrome.py <chrome> [switches...]: what chrome.* a Google page and another page see
import sys, tempfile
from playwright.sync_api import sync_playwright
JS = """async () => { const o = {keys: Object.keys(chrome).sort().join(), runtime: typeof chrome.runtime, rkeys: chrome.runtime ? Object.keys(chrome.runtime).sort().join() : ''};
 const ask = (id, m) => new Promise(r => { try { chrome.runtime.sendMessage(id, m, x => r(JSON.stringify(x || (chrome.runtime.lastError && chrome.runtime.lastError.message)).slice(0, 160))); } catch (e) { r(String(e).slice(0, 160)); } setTimeout(() => r('none'), 3000); });
 if (chrome.runtime) { o.hangouts = await ask('nkeimhogjdpnpccoofpliimaahmaaome', {method: 'cpu.getInfo'}); o.docs = await ask('ghbmnnjooekpmoecnnnilnnbdlolhkhi', {}); } return o; }"""
with sync_playwright() as p, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    c = p.chromium.launch_persistent_context(d, executable_path=sys.argv[1], headless=False, args=["--no-sandbox", *sys.argv[2:]], ignore_default_args=["--enable-automation", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions", "--disable-component-extensions-with-background-pages", "--disable-default-apps"])
    g = c.pages[0]; g.wait_for_timeout(4000)
    for u in ["https://www.google.com/robots.txt", "https://docs.google.com/robots.txt", "https://meet.google.com/robots.txt", "https://example.com/"]:
        try: g.goto(u, timeout=20000); print("  ", u, g.evaluate(JS), flush=True)
        except Exception as e: print("  ", u, str(e)[:200])
    c.close()
