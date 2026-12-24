import json, os, subprocess
from camoufox.utils import launch_options
have = set(x.strip() for l in subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout.splitlines() for x in l.split(","))
for i in range(10):
    o = launch_options(headless=True, os="linux", config={"aliasmode:canvasSeed": 1}, i_know_what_im_doing=True, executable_path=os.environ["CAMOUFOX_EXECUTABLE_PATH"])
    env = o["env"]; ks = sorted((k for k in env if k.startswith("CAMOU_CONFIG_")), key=lambda k: int(k.rsplit("_", 1)[1]))
    f = json.loads("".join(env[k] for k in ks)).get("fonts") or []
    print(len(f), sorted(set(f) & have), env.get("FONTCONFIG_FILE"))
    if i == 0 and env.get("FONTCONFIG_FILE"): print(open(env["FONTCONFIG_FILE"]).read()[:1500])
