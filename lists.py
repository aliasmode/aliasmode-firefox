# opens a page in stock Firefox 159 (marionette-free: -headless with a page that posts its lists)
import http.server, json, os, subprocess, sys, tempfile, threading, shutil
exe = sys.argv[1]; got = {}
PAGE = b"""<!doctype html><script>
const out={};
for (const t of ["webgl","webgl2"]) { const gl=document.createElement("canvas").getContext(t); if(!gl){out[t]=null;continue}
 const p={}; for (const k of [33901,33902,35376,3379,34076,34024,3386,36347,36348,36349,34921,34930,35660,35661,34047,36063,35071,32883,35657,35658,35659,37154,37157,35371,35373,35374,35375,35377,35379,35380,34045,35968,35978,35979,33000,33001,36183,34852]) { let v=null; try{v=gl.getParameter(k)}catch{}; p[k]=v&&v.length!==undefined&&typeof v!=="string"?[...v]:v }
 out[t]={ext:gl.getSupportedExtensions(),p,r:gl.getParameter(gl.RENDERER)} }
fetch("/r",{method:"POST",body:JSON.stringify(out)})</script>"""
done = threading.Event()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s): s.send_response(200); s.send_header("content-type","text/html"); s.end_headers(); s.wfile.write(PAGE)
    def do_POST(s): got.update(json.loads(s.rfile.read(int(s.headers["content-length"])))); s.send_response(204); s.end_headers(); done.set()
    def log_message(s,*a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
d = tempfile.mkdtemp(); open(d+"/user.js","w").write('user_pref("browser.shell.checkDefaultBrowser",false);user_pref("webgl.force-enabled",true);user_pref("webgl.disable-fail-if-major-performance-caveat",true);user_pref("browser.aboutwelcome.enabled",false);user_pref("datareporting.policy.dataSubmissionEnabled",false);\n')
p = subprocess.Popen([exe,"-no-remote","-profile",d,"http://127.0.0.1:%d/"%srv.server_port],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
done.wait(90); p.kill(); shutil.rmtree(d,ignore_errors=True)
json.dump(got,open(sys.argv[2],"w"),indent=1); print({k:(len(v["ext"]),v["r"]) if v else None for k,v in got.items()})
