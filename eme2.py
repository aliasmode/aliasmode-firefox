import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time, glob
what, exe, extra = sys.argv[1], sys.argv[2], sys.argv[3:]
PAGE = b"""<!doctype html><title>eme</title><script>
const send=o=>fetch('/r',{method:'POST',body:JSON.stringify(o)});
const v=(r,t='video/mp4; codecs="avc1.42E01E"')=>[Object.assign({contentType:t},r===undefined?{}:{robustness:r})];
const Q={};const add=(n,ks,c)=>Q[n]=[ks,[Object.assign({initDataTypes:['cenc'],videoCapabilities:v()},c)]];
const W='com.widevine.alpha';
add('basic',W,{});add('persistent-license',W,{sessionTypes:['persistent-license']});add('both',W,{sessionTypes:['temporary','persistent-license'],persistentState:'required'});
add('pstate-required',W,{persistentState:'required'});add('distinctive-required',W,{distinctiveIdentifier:'required'});
for(const r of ['','SW_SECURE_CRYPTO','SW_SECURE_DECODE','HW_SECURE_CRYPTO','HW_SECURE_DECODE','HW_SECURE_ALL'])add('rob:'+r,W,{videoCapabilities:v(r)});
for(const [n,t] of Object.entries({vp9:'video/webm; codecs="vp9"',vp9mp4:'video/mp4; codecs="vp09.00.10.08"',av1:'video/mp4; codecs="av01.0.05M.08"',hevc:'video/mp4; codecs="hvc1.1.6.L93.B0"',dv:'video/mp4; codecs="dvh1.05.06"',vp8:'video/webm; codecs="vp8"'}))add('codec:'+n,W,{videoCapabilities:v(undefined,t)});
for(const s of ['cbcs','cenc','cbcs-1-9'])Q['scheme:'+s]=[W,[{initDataTypes:['cenc'],videoCapabilities:[{contentType:'video/mp4; codecs="avc1.42E01E"',encryptionScheme:s}]}]];
for(const k of ['com.widevine.alpha.experiment','com.widevine.alpha.experiment2','com.microsoft.playready','com.microsoft.playready.recommendation','com.microsoft.playready.recommendation.3000','com.microsoft.playready.recommendation.esmvb','com.microsoft.playready.hardware','org.w3.clearkey','com.apple.fps','com.apple.fps.1_0'])add('ks:'+k,k,{});
add('pr3000:3000',"com.microsoft.playready.recommendation",{videoCapabilities:v('3000')});add('pr2000',"com.microsoft.playready.recommendation",{videoCapabilities:v('2000')});
(async()=>{for(let i=0;i<45;i++){try{await navigator.requestMediaKeySystemAccess(...Q.basic);break}catch(e){await new Promise(r=>setTimeout(r,1000))}}
 const o={};for(const [n,q] of Object.entries(Q)){try{const a=await navigator.requestMediaKeySystemAccess(...q);const c=a.getConfiguration();o[n]='yes '+[c.persistentState,c.distinctiveIdentifier,(c.sessionTypes||[]).join('+')].join('/')}catch(e){o[n]=e.name}}
 try{const a=await navigator.requestMediaKeySystemAccess(...Q.basic);const k=await a.createMediaKeys();for(const h of ['','1.0','2.2'])o['hdcp:'+h]=await k.getStatusForPolicy({minHdcpVersion:h}).catch(e=>e.name);
  for(const t of ['temporary','persistent-license'])try{k.createSession(t);o['session:'+t]='ok'}catch(e){o['session:'+t]=e.name}}catch(e){o.keys=String(e)}
 try{const a=await navigator.requestMediaKeySystemAccess(...Q['persistent-license']);const k=await a.createMediaKeys();const s=k.createSession('persistent-license');s.addEventListener('message',e=>{send({pl:e.message.byteLength})},{once:true});await s.generateRequest('cenc',Uint8Array.from(atob('AAAAW3Bzc2gAAAAA7e+LqXnWSs6jyCfc1R0h7QAAADsIARIQ62dqu8s0Xpa7z2FmMPGj2hoNd2lkZXZpbmVfdGVzdCIQZmtqM2xqYVNkZmFsa3IzaioCSEQyAA=='),c=>c.charCodeAt(0)));o.plreq='ok'}catch(e){o.plreq=String(e).slice(0,120)}
 await new Promise(r=>setTimeout(r,1500));send({done:o});})();
</script>"""
got = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("content-type", "text/html"); self.end_headers(); self.wfile.write(PAGE)
    def do_POST(self): got.append(json.loads(self.rfile.read(int(self.headers["content-length"])))); self.send_response(204); self.end_headers()
s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
prof = tempfile.mkdtemp()
if what == "ours":
    src = glob.glob(r"C:\Program Files\Google\Chrome\Application\*\WidevineCdm")[0]; v = json.load(open(os.path.join(src, "manifest.json")))["version"]; shutil.copytree(src, os.path.join(prof, "WidevineCdm", v))
subprocess.Popen([exe, f"--user-data-dir={prof}", "--no-first-run", "--no-default-browser-check", *extra, f"http://127.0.0.1:{s.server_port}/"])
end = time.time() + 80
while time.time() < end and not any("done" in g for g in got): time.sleep(0.3)
print("ROW", what, json.dumps(got), flush=True)
subprocess.run(["taskkill", "/F", "/T", "/IM", "chrome.exe"], capture_output=True); time.sleep(1)
