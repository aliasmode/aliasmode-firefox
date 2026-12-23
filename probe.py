"""probe.py <exe> <spec.json|-> <out.json>: the engine's CPU probe page, with the app's config and prefs"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading
HERE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"page"); TYPES={".html":"text/html",".woff":"font/woff",".ttf":"font/ttf",".b64":"text/plain"}
got={}; done=threading.Event(); exe,spec,out=sys.argv[1:4]
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a): pass
    def do_GET(s):
        p=os.path.join(HERE,os.path.basename(s.path.split("?")[0]) or "page.html")
        if not os.path.isfile(p): s.send_response(404); s.end_headers(); return
        b=open(p,"rb").read(); s.send_response(200); s.send_header("Content-Type",TYPES.get(os.path.splitext(p)[1],"application/octet-stream")); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s): got.update(json.loads(s.rfile.read(int(s.headers["Content-Length"])))); s.send_response(204); s.end_headers(); done.set()
srv=http.server.ThreadingHTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
d=tempfile.mkdtemp(prefix="xos-"); prefs={"browser.shell.checkDefaultBrowser":False,"datareporting.policy.dataSubmissionEnabled":False,"browser.aboutwelcome.enabled":False}; env=dict(os.environ)
if spec!="-":
    s=json.load(open(spec)); prefs.update(s["prefs"]); c=json.dumps(s["config"]); n=30000 if os.name!="nt" else 2000
    for i in range(0,len(c),n): env["CAMOU_CONFIG_%d"%(i//n+1)]=c[i:i+n]
open(d+"/user.js","w",encoding="utf-8").write("\n".join("user_pref(%s, %s);"%(json.dumps(k),json.dumps(v)) for k,v in prefs.items()))
p=subprocess.Popen([exe]+([] if os.environ.get("HEADED") else ["-headless"])+["-no-remote","-profile",d,"http://127.0.0.1:%d/page.html"%srv.server_port],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
ok=done.wait(200); p.kill(); p.wait(); shutil.rmtree(d,ignore_errors=True)
json.dump(got if ok else {"error":"timeout"},open(out,"w"),indent=1,sort_keys=True); print(out,len(got))
