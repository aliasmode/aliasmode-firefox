r"""
Verify a profile's canvas varies only what a machine rasterizes, and reads back
the same through every path.

aliasmode:canvasSeed gives each profile its own way to draw the curved parts of
text (canvas-profile-raster.patch), as another rasterizer would. Data a page
writes or decodes, colours, gradients and the shapes of a canvas drawn in
software are the same on every machine, so a page that finds a change there has
found a modified browser.
Text pixels that are the same for every profile on the machine link them. With a
seed:

  - putImageData then getImageData, toDataURL decoded through an <img>, and
    toBlob decoded through createImageBitmap give back every byte written;
  - solid pixel-aligned rectangles next to text read back as filled, and a
    gradient filling whole pixels within half a level of its exact blend;
  - pixels written after text was drawn read back as written;
  - text and shapes in one colour on an empty canvas read back in that colour,
    black as black, and only their cover varies; on a rectangle they keep the
    channel that both colours share;
  - shapes drawn in software are one picture for every seed: arcs, curves, their
    outlines and hairlines, and a polygon with or without curves of no length in
    it, which a page adds to find an engine that looks for curves;
  - a canvas with text reads back alike through getImageData, a second read,
    drawImage into another canvas, createImageBitmap, toDataURL, a pattern, a
    VideoFrame, a WebGL texture, a captured stream and a canvas a worker or the
    page draws on after transferControlToOffscreen();
  - WebGL scissored clears read back as cleared, and after a draw call
    readPixels agrees with drawImage into a 2D canvas and createImageBitmap;
  - the same seed reads the same text pixels on a second launch, and another
    seed other ones (no cross-profile link).

    python tests/patches/canvas-readback-round-trips.py
"""

import copy
import http.server
import json
import os
import sys
import threading

PROBE = """(async () => {
  const diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) n++; return n; };
  const ctx2d = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h;
    return [c, c.getContext('2d', { willReadFrequently: true })]; };
  const read = (c) => c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  const drawn = async (source, w, h) => { const [c, x] = ctx2d(w, h); x.drawImage(source, 0, 0); return read(c); };
  const decoded = (url) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
  const out = {};

  // Data the page wrote, round-tripped through the encoders and decoders.
  const [put, px] = ctx2d(64, 64);
  const want = px.createImageData(64, 64);
  for (let i = 0; i < want.data.length; i += 4) {
    want.data[i] = (i * 7) & 255; want.data[i + 1] = (i * 13) & 255; want.data[i + 2] = (i * 29) & 255; want.data[i + 3] = 255;
  }
  px.putImageData(want, 0, 0);
  out.put = [
    diff(read(put), want.data),
    diff(await drawn(await decoded(put.toDataURL('image/png')), 64, 64), want.data),
    diff(await drawn(await createImageBitmap(await new Promise((r) => put.toBlob(r, 'image/png'))), 64, 64), want.data),
  ];

  // Text over solid rectangles, then data written after the text.
  const [text, tx] = ctx2d(256, 64);
  tx.fillStyle = 'rgb(97,113,131)'; tx.fillRect(0, 0, 256, 64);
  tx.fillStyle = 'rgb(201,102,53)'; tx.fillRect(8, 24, 60, 30);
  tx.font = '14px sans-serif'; tx.fillStyle = '#123456';
  tx.fillText('Cwm fjordbank glyphs vext quiz', 4, 14);
  tx.beginPath(); tx.arc(200, 40, 15, 0, Math.PI * 2); tx.strokeStyle = '#a0f'; tx.stroke();
  const tile = tx.createImageData(16, 16);
  for (let i = 0; i < tile.data.length; i += 4) {
    tile.data[i] = (i * 11) & 255; tile.data[i + 1] = (i * 5) & 255; tile.data[i + 2] = (i * 3) & 255; tile.data[i + 3] = 255;
  }
  tx.putImageData(tile, 100, 40);
  const first = read(text);
  let rects = 0;
  for (let y = 20; y < 64; y++) for (let x = 0; x < 160; x++) {
    if (x >= 100 && x < 116 && y >= 40 && y < 56) continue;
    const i = (y * 256 + x) * 4, inside = x >= 8 && x < 68 && y >= 24 && y < 54;
    const e = inside ? [201, 102, 53] : [97, 113, 131];
    if (first[i] !== e[0] || first[i + 1] !== e[1] || first[i + 2] !== e[2] || first[i + 3] !== 255) rects++;
  }
  out.rects = rects;
  out.tile = diff(tx.getImageData(100, 40, 16, 16).data, tile.data);
  out.text = [
    diff(read(text), first),
    diff(await drawn(text, 256, 64), first),
    diff(await drawn(await createImageBitmap(text), 256, 64), first),
    diff(await drawn(await decoded(text.toDataURL()), 256, 64), first),
  ];
  // The same canvas as the source of everything else that takes one.
  const via = {};
  { const [c, x] = ctx2d(256, 64); x.fillStyle = x.createPattern(text, 'no-repeat'); x.fillRect(0, 0, 256, 64);
    via.pattern = diff(read(c), first); }
  { const f = new VideoFrame(text, { timestamp: 0 }); via.videoFrame = diff(await drawn(f, 256, 64), first); f.close(); }
  { const g = document.createElement('canvas').getContext('webgl'), p = new Uint8Array(256 * 64 * 4);
    g.bindTexture(g.TEXTURE_2D, g.createTexture());
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, text);
    g.bindFramebuffer(g.FRAMEBUFFER, g.createFramebuffer());
    g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, g.getParameter(g.TEXTURE_BINDING_2D), 0);
    g.readPixels(0, 0, 256, 64, g.RGBA, g.UNSIGNED_BYTE, p); via.texture = diff(p, first); }
  { const video = document.createElement('video'); video.muted = true; video.srcObject = text.captureStream();
    await video.play();
    // The stream takes a frame when the canvas is drawn on: the same colour again.
    for (const end = performance.now() + 5000; via.stream !== 0 && performance.now() < end;) {
      tx.fillStyle = 'rgb(97,113,131)'; tx.fillRect(255, 63, 1, 1);
      await new Promise((r) => setTimeout(r, 100));
      via.stream = diff(await drawn(video, 256, 64), first);
    }
    video.srcObject.getTracks().forEach((t) => t.stop()); }
  // The same drawing on a canvas whose context lives behind an OffscreenCanvas.
  const paint = (x) => { x.fillStyle = 'rgb(97,113,131)'; x.fillRect(0, 0, 256, 64); x.fillStyle = '#123456';
    x.font = '14px sans-serif'; x.fillText('Cwm fjordbank glyphs vext quiz', 4, 14);
    const d = x.createImageData(16, 16); d.data.fill(255); for (let i = 0; i < 1024; i += 4) d.data[i] = (i * 11) & 255;
    x.putImageData(d, 100, 40); return x.getImageData(0, 0, 256, 64).data; };
  const settled = async (c, want) => { let n = -1;
    for (const end = performance.now() + 5000; n !== 0 && performance.now() < end;) {
      await new Promise((r) => setTimeout(r, 50)); n = diff(await drawn(c, 256, 64), want); }
    return n; };
  { const [c] = [document.createElement('canvas')]; c.width = 256; c.height = 64;
    const want = paint(c.transferControlToOffscreen().getContext('2d'));
    via.placeholder = await settled(c, want); }
  { const c = document.createElement('canvas'); c.width = 256; c.height = 64;
    const w = new Worker(URL.createObjectURL(new Blob([`const paint = ${paint};
      onmessage = (e) => { const x = e.data.getContext('2d'); postMessage(paint(x)); };`])));
    const o = c.transferControlToOffscreen();
    const want = await new Promise((ok, no) => { w.onmessage = (e) => ok(e.data); w.onerror = (e) => no(e.message); w.postMessage(o, [o]); });
    via.workerPlaceholder = await settled(c, want); }
  out.via = via;
  let h = 0x811c9dc5;
  for (let y = 0; y < 20; y++) for (let x = 0; x < 256 * 4; x++) h = Math.imul(h ^ first[y * 1024 + x], 16777619) >>> 0;
  out.textHash = h.toString(16);

  // A gradient filling whole pixels, and text drawn after it whose ink starts
  // on the row below: a known answer, within half a level of the exact blend
  // on every machine.
  const [grad, gx] = ctx2d(96, 48);
  const g = gx.createLinearGradient(0, 0, 96, 0);
  g.addColorStop(0, 'rgb(20,200,90)'); g.addColorStop(1, 'rgb(230,40,160)');
  gx.fillStyle = g; gx.fillRect(0, 20, 96, 8);
  gx.fillStyle = '#000'; gx.font = '13px serif';
  gx.fillText('Cwm fjordbank', 2, 28 + Math.ceil(gx.measureText('Cwm fjordbank').actualBoundingBoxAscent));
  gx.beginPath(); gx.arc(80, 8, 6, 0, Math.PI * 2); gx.fill();
  const gd = read(grad);
  let blendOff = 0;
  for (let y = 20; y < 28; y++) for (let x = 0; x < 96; x++) {
    const at = (y * 96 + x) * 4, t = (x + 0.5) / 96;
    const e = [20 + 210 * t, 200 - 160 * t, 90 + 70 * t];
    for (let c = 0; c < 3; c++) if (Math.abs(gd[at + c] - e[c]) >= 1.5) { blendOff++; break; }
  }
  out.gradient = blendOff;

  // One colour on an empty canvas is that colour in every pixel, and a blend of
  // two colours keeps the channel they share. Stock rounds values between 0 and
  // 255 to two levels off in the first and one in the second.
  const ink = (x, colour) => { x.fillStyle = colour; x.font = '15px sans-serif';
    x.fillText('Cwm fjordbank glyphs vext quiz', 4, 22); x.beginPath(); x.arc(234, 20, 12, 0, 7); x.fill(); };
  const hashed = (d) => { let h = 0x811c9dc5; for (const v of d) h = Math.imul(h ^ v, 16777619) >>> 0; return h.toString(16); };
  out.colours = {};
  for (const [name, want] of Object.entries({ black: [0, 0, 0], white: [255, 255, 255], red: [255, 0, 0], blue: [0, 102, 153] })) {
    const [c, x] = ctx2d(256, 40);
    ink(x, `rgb(${want})`);
    const d = read(c);
    let off = 0;
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] >= 128 && want.some((v, k) => Math.abs(d[i + k] - v) > (v % 255 ? 2 : 0))) off++;
    }
    out.colours[name] = [off, hashed(d)];
  }
  { const [c, x] = ctx2d(256, 40);
    x.fillStyle = '#f60'; x.fillRect(0, 0, 256, 40); ink(x, '#069');
    const d = read(c);
    let off = 0;
    for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i + 1] - 102) > 1 || d[i + 3] !== 255) off++;
    out.colours.blend = [off, hashed(d)]; }

  // No GPU draws a canvas with willReadFrequently, so its shapes are the same on every machine.
  const polygon = (curves) => { const [c, x] = ctx2d(96, 96); x.beginPath(); x.moveTo(10.3, 12.7);
    if (curves) x.quadraticCurveTo(10.3, 12.7, 10.3, 12.7);
    x.lineTo(90.1, 33.3); x.lineTo(55.5, 91.2);
    if (curves) x.bezierCurveTo(55.5, 91.2, 55.5, 91.2, 55.5, 91.2);
    x.closePath(); x.fill(); return read(c); };
  out.polygon = [diff(polygon(true), polygon(false)), hashed(polygon(false))];
  { const [c, x] = ctx2d(128, 96);
    x.fillStyle = '#39c'; x.beginPath(); x.arc(40.3, 41.7, 30.2, 0, 7); x.fill();
    x.fillStyle = '#c36'; x.beginPath(); x.ellipse(88, 40, 33, 14.5, .4, 0, 5); x.fill();
    for (const width of [1, 5]) { x.lineWidth = width; x.beginPath(); x.moveTo(3, 80 - 9 * width);
      x.bezierCurveTo(40, 10, 70, 120, 124, 30); x.quadraticCurveTo(100, 90, 60, 92); x.stroke(); }
    out.shapes = hashed(read(c)); }

  // WebGL: scissored clears, then a draw call.
  const gc = document.createElement('canvas'); gc.width = gc.height = 64;
  const gl = gc.getContext('webgl', { preserveDrawingBuffer: true, antialias: false });
  const pixels = () => { const p = new Uint8Array(64 * 64 * 4); gl.readPixels(0, 0, 64, 64, gl.RGBA, gl.UNSIGNED_BYTE, p); return p; };
  const quads = [[0, 0, 51, 102, 153], [32, 0, 201, 60, 90], [0, 32, 90, 201, 60], [32, 32, 17, 34, 68]];
  gl.enable(gl.SCISSOR_TEST);
  for (const q of quads) { gl.scissor(q[0], q[1], 32, 32); gl.clearColor(q[2] / 255, q[3] / 255, q[4] / 255, 1); gl.clear(gl.COLOR_BUFFER_BIT); }
  gl.disable(gl.SCISSOR_TEST);
  const flat = pixels();
  let cleared = 0;
  for (let y = 0; y < 64; y++) for (let x = 0; x < 64; x++) {
    const q = quads[(y >= 32 ? 2 : 0) + (x >= 32 ? 1 : 0)], i = (y * 64 + x) * 4;
    if (flat[i] !== q[2] || flat[i + 1] !== q[3] || flat[i + 2] !== q[4] || flat[i + 3] !== 255) cleared++;
  }
  out.cleared = cleared;
  const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return o; };
  const p = gl.createProgram();
  gl.attachShader(p, sh(gl.VERTEX_SHADER, 'attribute vec2 a;varying vec2 v;void main(){v=a;gl_Position=vec4(a,0.,1.);}'));
  gl.attachShader(p, sh(gl.FRAGMENT_SHADER, 'precision mediump float;varying vec2 v;void main(){gl_FragColor=vec4(v*.5+.5,sin(v.x*9.)*.5+.5,1.);}'));
  gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p); gl.useProgram(p);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, 0, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3);
  const full = pixels();
  const flipped = new Uint8Array(full.length);
  for (let y = 0; y < 64; y++) flipped.set(full.subarray((63 - y) * 256, (64 - y) * 256), y * 256);
  out.gl = [
    diff(pixels(), full),
    diff(await drawn(gc, 64, 64), flipped),
    diff(await drawn(await createImageBitmap(gc), 64, 64), flipped),
  ];
  return out;
})().then((out) => { document.documentElement.dataset.out = JSON.stringify(out); },
          (e) => { document.documentElement.dataset.out = JSON.stringify({ error: String(e) }); });"""


def identity(seed: int) -> dict:
    """Launch options with one identity drawn once, as a profile keeps it."""
    from camoufox.utils import launch_options
    # The host's own OS: an identity of another OS gets the launcher's canvas
    # placeholder, not the seed's pixels.
    host = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    kwargs = dict(headless=True, os=host, config={"aliasmode:canvasSeed": seed},
                  canvas_noise=False, i_know_what_im_doing=True)
    if os.environ.get("CAMOUFOX_EXECUTABLE_PATH"):
        kwargs["executable_path"] = os.environ["CAMOUFOX_EXECUTABLE_PATH"]
    options = launch_options(**kwargs)
    # The launcher leaves a Linux identity the fonts of the package only, which have no letters: text is boxes, and
    # straight edges are the same for every seed. The app gives it the computer's fonts.
    options["env"].pop("FONTCONFIG_FILE", None)
    return options


def with_seed(options: dict, seed: int) -> dict:
    """The same identity with another canvas seed."""
    options = copy.deepcopy(options)
    env = options["env"]
    keys = sorted((k for k in env if k.startswith("CAMOU_CONFIG_")), key=lambda k: int(k.rsplit("_", 1)[1]))
    config = json.loads("".join(env.pop(k) for k in keys))
    config["aliasmode:canvasSeed"] = seed
    env["CAMOU_CONFIG_1"] = json.dumps(config)
    return options


def probe(port: int, options: dict) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.firefox.launch(**options)
        try:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/")
            # The probe runs as the page's own script: canvas pixels are read in
            # the page's world, as a site reads them.
            page.wait_for_function("() => document.documentElement.dataset.out")
            out = json.loads(page.evaluate("() => document.documentElement.dataset.out"))
            if "error" in out:
                raise RuntimeError(out["error"])
            return out
        finally:
            browser.close()


def main() -> int:
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>canvas</title><script>" + PROBE.encode() + b"</script>")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        options = identity(1234567)
        if sys.platform == "win32":
            # The first browser that a new Windows starts draws a few pixels of
            # text differently, stock Firefox too.
            probe(port, options)
        first, second = probe(port, options), probe(port, options)
        other = probe(port, with_seed(options, 7654321))
        # What the machine's own renderer rounds, which is nothing on a processor.
        none = probe(port, with_seed(options, 0))
    finally:
        server.shutdown()
    print(f"  seed 1234567, launch 1: {json.dumps(first)}")
    print(f"  seed 1234567, launch 2: text {second['textHash']}")
    print(f"  seed 7654321          : text {other['textHash']}")
    print(f"  no seed               : gradient {none['gradient']}, colours {json.dumps(none['colours'])}")
    failures = []
    for run in (first, other):
        if any(run["put"]):
            failures.append(f"written pixels changed (direct, via <img>, via ImageBitmap): {run['put']}")
        if run["rects"]:
            failures.append(f"{run['rects']} pixels of solid rectangles next to text read back changed")
        if run["gradient"] != none["gradient"]:
            failures.append(f"{run['gradient']} pixels of a gradient fill read back off its exact blend")
        if run["tile"]:
            failures.append(f"{run['tile']} bytes written after the text read back changed")
        if any(run["text"]):
            failures.append(f"text reads back differently by path (again, drawImage, ImageBitmap, toDataURL): {run['text']}")
        raw = {name: count for name, count in run["via"].items() if count}
        if raw:
            failures.append(f"text reads back differently where the canvas is a source: {raw}")
        for name, (off, _) in run["colours"].items():
            if off != none["colours"][name][0]:
                failures.append(f"{off} pixels of {name} text and shapes read back in another colour")
        if run["polygon"][0]:
            failures.append(f"{run['polygon'][0]} bytes of a polygon change with curves of no length in it")
        if run["cleared"]:
            failures.append(f"{run['cleared']} pixels of WebGL clears read back changed")
        if any(run["gl"]):
            failures.append(f"a WebGL draw reads back differently by path (again, drawImage, ImageBitmap): {run['gl']}")
    if first["textHash"] != second["textHash"]:
        failures.append("the same seed read other text pixels on its second launch")
    if first["textHash"] == other["textHash"]:
        failures.append("two seeds read the same text pixels: profiles are linkable")
    if (first["polygon"][1], first["shapes"]) != (other["polygon"][1], other["shapes"]):
        failures.append("two seeds draw other shapes in software: every machine draws them alike")
    for name, (_, pixels) in first["colours"].items():
        if pixels == other["colours"][name][1]:
            failures.append(f"two seeds read the same pixels of {name} text: profiles are linkable")
    print()
    if failures:
        for f in sorted(set(failures)):
            print(f"FAIL: {f}")
        return 1
    print("PASS: written data round-trips exactly, rasterized pixels are the seed's on every path.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
