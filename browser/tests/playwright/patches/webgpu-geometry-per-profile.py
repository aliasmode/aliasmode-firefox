"""
Verify a profile draws WebGPU geometry in its own places, and that nothing a page
copies or computes shows it.

Two profiles on one computer share a GPU, so stock draws the same WebGPU image for
both and links them. zz-webgpu-geometry-per-profile.patch moves a vertex by the
rule of WebGL (webgl-geometry-per-profile.py), with the same amounts. With a seed:

  - data drawn from a texture over the whole viewport, tiles, a part of a
    texture, and shapes whose corners lie on whole or half pixels are drawn as
    without a seed, and one shape at two places is one picture;
  - a scene is the same picture as an indexed or an indirect draw, in two calls,
    in a bundle, beside another pipeline, and with a pass for the depth before it;
  - the scenes fingerprint pages draw, and one in perspective, read the same on a
    second launch and differently for another seed (no cross-profile link);
  - a picture of a few pixels stays within the rounding of two computers.

With aliasmode:exactGeometry every picture is the one of the profile without a
seed.

Needs an adapter: on Linux a Vulkan driver, for example Mesa's lavapipe or the
SwiftShader of a Chromium (VK_DRIVER_FILES names its .json file).

    python browser/tests/playwright/patches/webgpu-geometry-per-profile.py
"""

import http.server
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

DRAW = """async () => {
    const adapter = await navigator.gpu?.requestAdapter();
    if (!adapter) return null;
    const device = await adapter.requestDevice(), errors = [];
    device.onuncapturederror = (event) => errors.push(event.error.message);
    const W = 160, H = 96, format = 'rgba8unorm', out = {exact: {}, grid: {}, scenes: {}};
    const differs = (a, b) => a.filter((v, i) => v !== b[i]).length;
    const hash = (bytes) => { let h = 0x811c9dc5; for (const b of bytes) h = Math.imul(h ^ b, 0x01000193); return h >>> 0; };

    const VERTEX = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
        @vertex fn v(@location(0) p: vec2f) -> V { return V(vec4f(p, 0, 1), p * vec2f(.5, -.5) + .5); }`;
    const COPY = `@group(0) @binding(0) var t: texture_2d<f32>; @group(0) @binding(1) var s: sampler;
        @fragment fn f(i: V) -> @location(0) vec4f { return textureSample(t, s, i.u); }`;
    const COLOURS = '@fragment fn f(i: V) -> @location(0) vec4f { return vec4f(i.u, .5, 1); }';
    const FLAT = '@fragment fn f() -> @location(0) vec4f { return vec4f(1, .4, .2, 1); }';

    let seed = 7;
    const picture = new Uint8Array(W * H * 4).map((_, i) =>
        i % 4 === 3 ? 255 : (seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16 & 255);
    const texture = device.createTexture({size: [W, H], format, usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST});
    device.queue.writeTexture({texture}, picture, {bytesPerRow: W * 4}, [W, H]);

    const buffer = (data, usage) => {
        const made = device.createBuffer({size: data.byteLength, usage: usage | GPUBufferUsage.COPY_DST});
        device.queue.writeBuffer(made, 0, data);
        return made;
    };
    // One picture of `shapes`, each {code, points, topology, filter, way, depth}, in one render pass.
    const scene = async (width, height, samples, shapes, viewport) => {
        const attachment = GPUTextureUsage.RENDER_ATTACHMENT, size = [width, height];
        const target = device.createTexture({size, format, usage: attachment | GPUTextureUsage.COPY_SRC});
        const many = samples > 1 && device.createTexture({size, format, usage: attachment, sampleCount: samples});
        const depth = device.createTexture({size, format: 'depth24plus', usage: attachment, sampleCount: samples});
        const encoder = device.createCommandEncoder();
        const pass = encoder.beginRenderPass({
            colorAttachments: [{view: (many || target).createView(), resolveTarget: many ? target.createView() : undefined,
                                loadOp: 'clear', storeOp: 'store', clearValue: [0, 0, 0, 1]}],
            depthStencilAttachment: {view: depth.createView(), depthLoadOp: 'clear', depthStoreOp: 'store', depthClearValue: 1}});
        if (viewport) pass.setViewport(...viewport, 0, 1);
        for (const {code, points, topology = 'triangle-list', filter, way = 'direct', depth: compare = 'always', mask = 15} of shapes) {
            const module = device.createShaderModule({code}), count = points.length / 2;
            const pipeline = device.createRenderPipeline({
                layout: 'auto', primitive: {topology}, multisample: {count: samples},
                vertex: {module, buffers: [{arrayStride: 8, attributes: [{shaderLocation: 0, offset: 0, format: 'float32x2'}]}]},
                fragment: {module, targets: [{format, writeMask: mask}]},
                depthStencil: {format: 'depth24plus', depthWriteEnabled: true, depthCompare: compare}});
            const to = way === 'bundle' ? device.createRenderBundleEncoder({colorFormats: [format], depthStencilFormat: 'depth24plus', sampleCount: samples}) : pass;
            to.setPipeline(pipeline);
            to.setVertexBuffer(0, buffer(new Float32Array(points), GPUBufferUsage.VERTEX));
            if (filter) to.setBindGroup(0, device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [
                {binding: 0, resource: texture.createView()},
                {binding: 1, resource: device.createSampler({minFilter: filter, magFilter: filter})}]}));
            if (way.startsWith('indexed')) to.setIndexBuffer(buffer(Uint32Array.from({length: count}, (_, i) => i), GPUBufferUsage.INDEX), 'uint32');
            if (way === 'indirect') to.drawIndirect(buffer(new Uint32Array([count, 1, 0, 0]), GPUBufferUsage.INDIRECT), 0);
            else if (way === 'indexed indirect') to.drawIndexedIndirect(buffer(new Uint32Array([count, 1, 0, 0, 0]), GPUBufferUsage.INDIRECT), 0);
            else if (way === 'indexed') to.drawIndexed(count);
            else if (way === 'in two calls') for (const first of [0, 3]) to.draw(3, 1, first);
            else to.draw(count);
            if (way === 'bundle') pass.executeBundles([to.finish()]);
        }
        pass.end();
        const row = Math.ceil(width / 64) * 256;
        const read = device.createBuffer({size: row * height, usage: GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
        encoder.copyTextureToBuffer({texture: target}, {buffer: read, bytesPerRow: row}, size);
        device.queue.submit([encoder.finish()]);
        await read.mapAsync(GPUMapMode.READ);
        const bytes = new Uint8Array(read.getMappedRange()), pixels = new Uint8Array(width * height * 4);
        for (let y = 0; y < height; y++) pixels.set(bytes.subarray(y * row, y * row + width * 4), y * width * 4);
        return pixels;
    };

    // A picture over the whole viewport.
    const QUAD = [-1, -1, 1, -1, -1, 1, 1, 1], TRIANGLE = [-1, -1, 3, -1, -1, 3];
    for (const samples of [1, 4]) for (const filter of ['nearest', 'linear'])
        for (const [name, points] of [['quad', QUAD], ['triangle', TRIANGLE]])
            out.exact[`${name} ${filter} ${samples}`] = differs(
                await scene(W, H, samples, [{code: VERTEX + COPY, points, topology: 'triangle-strip', filter}]), picture);

    // Shapes on the pixel grid, their corners in pixels from the top left.
    const box = (left, top, right, bottom) => [left, top, right, top, left, bottom, left, bottom, right, top, right, bottom];
    const clip = (points, width, height) => points.map((v, i) => i % 2 ? 1 - v / height * 2 : v / width * 2 - 1);
    const tiles = [0, 1, 2, 3, 4, 5, 6, 7].flatMap((i) => box(i % 4 * 40, (i >> 2) * 48, i % 4 * 40 + 40, (i >> 2) * 48 + 48));
    for (const samples of [1, 4]) {
        for (const [name, width, height, fragment, points, filter, viewport] of [
            ['tiles', W, H, COPY, tiles, 'linear'],
            ['part of a picture', W, H, COPY, box(37, 21, 101, 69), 'linear'],
            ['picture in a viewport', W, H, COPY, box(0, 0, W, H), 'linear', [37, 21, 64, 48]],
            ['whole pixels', W, H, COLOURS, box(40, 24, 104, 72)],
            ['half pixels', W, H, COLOURS, box(20.5, 10.5, 90.5, 60.5)],
            ['rows through pixel centres', 300, 150, FLAT, box(15, 7.5, 285, 142.5)],
            ['diagonals', W, H, FLAT, [16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30]],
        ]) {
            const pixels = await scene(width, height, samples, [{code: VERTEX + fragment, points: clip(points, width, height), filter}], viewport);
            out.grid[`${name} ${samples}`] = hash(pixels);
            if (name === 'tiles') out.exact[`${name} ${samples}`] = differs(pixels, picture);
        }
    }

    // One shape at two places a whole number of pixels apart.
    const SHAPE = [3.3, 2.71, 40.62, 9.12, 17.9, 37.45, 17.9, 37.45, 40.62, 9.12, 44.2, 44.9];
    for (const samples of [1, 4]) {
        const seen = [];
        for (const [left, top] of [[5, 3], [78, 41]]) {
            const code = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
                @vertex fn v(@location(0) p: vec2f) -> V {
                    return V(vec4f((p + vec2f(${left}, ${top})) / vec2f(${W / 2}, -${H / 2}) + vec2f(-1, 1), 0, 1), p / 48); }` + COLOURS;
            const pixels = await scene(W, H, samples, [{code, points: SHAPE}]);
            seen.push(Array.from({length: 48}, (_, y) => Array.from(pixels.subarray(((top + y) * W + left) * 4, ((top + y) * W + left + 48) * 4))).flat());
        }
        // Stock Chrome also gives a pixel here and there a colour one step away, so only more than that counts.
        out.exact[`one shape at two places ${samples}`] = seen[0].filter((v, i) => Math.abs(v - seen[1][i]) > 1).length;
    }

    // One scene drawn in different ways, and with a pass for the depth before it.
    const LEFT = clip(SHAPE.map((v, i) => v + (i % 2 ? 21 : 4)), W, H), RIGHT = clip(SHAPE.map((v, i) => v + (i % 2 ? 33 : 91)), W, H);
    const left = {code: VERTEX + COLOURS, points: LEFT}, right = {code: VERTEX + FLAT, points: RIGHT, topology: 'triangle-strip'};
    const one = await scene(W, H, 1, [left]), two = await scene(W, H, 1, [right]);
    for (const way of ['indexed', 'bundle', 'indirect', 'indexed indirect', 'in two calls'])
        out.exact[`the scene ${way}`] = differs(await scene(W, H, 1, [{...left, way}]), one);
    out.exact['two pipelines in one pass'] = differs(await scene(W, H, 1, [left, right]), one.map((v, i) => Math.max(v, two[i])));
    out.exact['depth first'] = differs(await scene(W, H, 1, [{...left, mask: 0, depth: 'less'}, {...left, depth: 'equal'}]), one);

    // The scenes pages draw to tell computers apart, some with corners on whole pixels, and one in perspective.
    const POINTS = [-.2, -.9, .4, -.26, 0, .732134444];
    const FAN = Array.from({length: 60}, (_, i) => [0, 0, .5 * Math.cos(i / 9), .5 * Math.sin(i / 9), .5 * Math.cos((i + 1) / 9), .5 * Math.sin((i + 1) / 9)]).flat();
    const PERSPECTIVE = `struct V { @builtin(position) p: vec4f, @location(0) u: vec2f }
        @vertex fn v(@location(0) p: vec2f) -> V { return V(vec4f(p.x * 1.2, p.y * 2.4 + .1, .9, 1.9 + p.x * .7), p * .5 + .5); }`;
    for (const [name, width, height, vertex, points, topology] of [
        ['triangle', 300, 150, VERTEX, POINTS],
        ['triangle on whole pixels', 300, 300, VERTEX, [-.2, -.9, .4, -.26, 0, .8]],
        ['wide triangle', W, H, VERTEX, [-1, -1, 1, -1, 0, 1]],
        ['strip', 300, 150, VERTEX, [-.9, -.7, .8, -.7, 0, .5, .77, .61], 'triangle-strip'],
        ['lines', 300, 150, VERTEX, [-.9, -.7, .8, -.7, 0, .5, -.9, -.7], 'line-strip'],
        ['fan', 256, 128, VERTEX, FAN],
        ['perspective', 256, 256, PERSPECTIVE, QUAD.map((v) => v * .6), 'triangle-strip'],
    ]) out.scenes[name] = hash(await scene(width, height, 4, [{code: vertex + COLOURS, points, topology}]));
    // The red of one triangle over a small viewport, with a corner that moves.
    out.small = {};
    for (const size of [4, 8]) out.small[size] = Array.from(
        await scene(size, size, 1, [{code: VERTEX + COLOURS, points: [-5, 0, 3, -7, 3, 7]}])).filter((_, i) => i % 4 === 0);
    return {...out, errors};
}"""
PAGE = f"""<!doctype html><title>webgpu</title><pre id=out></pre><script>
({DRAW})().then((r) => out.textContent = JSON.stringify(r), (e) => out.textContent = JSON.stringify(String(e)));
</script>"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGE.encode())

    def log_message(self, *_args):
        pass


def probe(url, seed, **more):
    from playwright.sync_api import sync_playwright

    # Firefox reads these prefs once, before Playwright's own arrive.
    prefs = {"dom.webgpu.enabled": True, "gfx.webgpu.ignore-blocklist": True}
    env = {**os.environ, "CAMOU_PREFS_1": json.dumps(prefs),
           "CAMOU_CONFIG_1": json.dumps({"aliasmode:canvasSeed": seed, **more} if seed else {})}
    with sync_playwright() as p:
        browser = p.firefox.launch(executable_path=str(resolve_binary()), headless=True, env=env)
        try:
            page = browser.new_page()
            page.goto(url)
            page.wait_for_function("document.getElementById('out').textContent", timeout=90000)
            return json.loads(page.evaluate("document.getElementById('out').textContent"))
        finally:
            browser.close()


def main() -> int:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/"
    none = probe(url, None)
    if none is None:
        print("SKIP: no WebGPU adapter on this computer")
        return 0
    first, second, other = probe(url, 2), probe(url, 2), probe(url, 13)
    exact = probe(url, 2, **{"aliasmode:exactGeometry": True})
    failures = []
    for name, run in (("no seed", none), ("seed 2", first), ("seed 13", other)):
        print(f"  {name}: {json.dumps(run)}")
        if not isinstance(run, dict) or run["errors"]:
            failures.append(f"{name}: the page got an error")
            continue
        changed = {key: count for key, count in run["exact"].items() if count}
        if changed:
            failures.append(f"{name}: not the same picture: {changed}")
        changed = [key for key, value in run["grid"].items() if value != none["grid"][key]]
        if changed:
            failures.append(f"{name}: shapes on the pixel grid are not drawn as without a seed: {changed}")
        far = {size: max(abs(a - b) for a, b in zip(red, none["small"][size])) for size, red in run["small"].items()}
        if max(far.values()) > 1:
            failures.append(f"{name}: a small picture is further from the one without a seed than a rounding: {far} levels")
    if not failures:
        if exact != none:
            failures.append(f"with aliasmode:exactGeometry the pictures are not those without a seed: {exact}")
        if first["scenes"] != second["scenes"]:
            failures.append(f"the same seed draws other scenes on its second launch: {second['scenes']}")
        for scene in none["scenes"]:
            if len({run["scenes"][scene] for run in (first, other, none)}) != 3:
                failures.append(f"two seeds, or a seed and none, draw the same {scene}: profiles are linkable")
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
