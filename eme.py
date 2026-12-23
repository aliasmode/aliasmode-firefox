import http.server, json, subprocess, sys, tempfile, threading, time
what, exe, extra = sys.argv[1], sys.argv[2], sys.argv[3:]
PAGE = b"""<!doctype html><title>eme</title><script>
const send=o=>fetch('/r',{method:'POST',body:JSON.stringify(o)});
const b64=b=>btoa(String.fromCharCode(...new Uint8Array(b)));
const pssh=Uint8Array.from(atob('AAAAW3Bzc2gAAAAA7e+LqXnWSs6jyCfc1R0h7QAAADsIARIQ62dqu8s0Xpa7z2FmMPGj2hoNd2lkZXZpbmVfdGVzdCIQZmtqM2xqYVNkZmFsa3IzaioCSEQyAA=='),c=>c.charCodeAt(0));
(async()=>{for(let i=0;i<60;i++){try{
 const a=await navigator.requestMediaKeySystemAccess('com.widevine.alpha',[{initDataTypes:['cenc'],videoCapabilities:[{contentType:'video/mp4; codecs="avc1.42E01E"'}]}]);
 const k=await a.createMediaKeys();const s=k.createSession('temporary');
 s.addEventListener('message',async e=>{const m=new Uint8Array(e.message);const text=String.fromCharCode(...m).replace(/[^ -~]+/g,'|').slice(0,900);send({ok:1,type:e.messageType,bytes:m.length,head:b64(m.slice(0,24)),text});},{once:true});
 await s.generateRequest('cenc',pssh);return;}catch(e){if(i%10==0)send({err:String(e)});await new Promise(r=>setTimeout(r,1000));}}
 send({ok:0});})();
</script>"""
got = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self): got.append(json.loads(self.rfile.read(int(self.headers["content-length"])))); self.send_response(204); self.end_headers()
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
subprocess.Popen([exe, f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--no-default-browser-check", *extra, f"http://127.0.0.1:{s.server_port}/"])
end = time.time() + 75
while time.time() < end and not any("ok" in g for g in got): time.sleep(0.3)
print("ROW", what, json.dumps(got[-1] if got else None), flush=True)
subprocess.run(["taskkill", "/F", "/T", "/IM", "chrome.exe"], capture_output=True); time.sleep(1)
