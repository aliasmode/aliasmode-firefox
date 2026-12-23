"""A profile's zone when the computer's zone changes: python tz.py <exe>"""
import http.server, json, subprocess, sys, tempfile, threading, time
exe = sys.argv[1]; last = {}
PAGE = b"<!doctype html><script>const w=new Worker(URL.createObjectURL(new Blob(['onmessage=()=>postMessage(Intl.DateTimeFormat().resolvedOptions().timeZone)'])));let wz;w.onmessage=e=>wz=e.data;setInterval(()=>{w.postMessage(0);fetch('/r',{method:'POST',body:JSON.stringify([Intl.DateTimeFormat().resolvedOptions().timeZone,wz,String(new Date()),document.lastModified])})},300)</script>"
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self): last["v"] = json.loads(self.rfile.read(int(self.headers["content-length"]))); self.send_response(204); self.end_headers()
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
subprocess.run(["tzutil", "/s", "Pacific Standard Time"])
subprocess.Popen([exe, f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--no-default-browser-check", "--fingerprint=12345", "--fingerprint-platform=windows", "--fingerprint-timezone=Asia/Kolkata", f"http://127.0.0.1:{s.server_port}/"])
end = time.time() + 30
while time.time() < end and "v" not in last: time.sleep(0.3)
time.sleep(3); print("TZ before", last.get("v"), flush=True)
subprocess.run(["tzutil", "/s", "Tokyo Standard Time"])
import ctypes; ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1E, 0, 0, 2, 1000, None)
time.sleep(5); print("TZ after", last.get("v"), flush=True)
subprocess.run(["taskkill", "/F", "/T", "/IM", "chrome.exe"], capture_output=True)
