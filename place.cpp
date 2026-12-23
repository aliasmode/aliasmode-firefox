// place.cpp <metal|gl|vulkan|d3d11>: what a WebGL context draws, as rows. APOSTATE_* in the environment are the amounts.
#define EGL_EGLEXT_PROTOTYPES 1
#define GL_GLEXT_PROTOTYPES 1
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <EGL/eglext_angle.h>
#include <GLES3/gl3.h>
#include <GLES2/gl2ext.h>
#include <GLES2/gl2ext_angle.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <cstring>
#include <string>
#include <vector>
#include "platform/PlatformMethods.h"
static bool Cap(angle::PlatformMethods *, const char *name, int64_t *value) {
    const char *v = getenv(name); if (!v) return false; *value = atoll(v); return true; }
constexpr int W = 160, H = 96;
static uint32_t Hash(const void *d, size_t n) { uint32_t h = 0x811c9dc5; for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t *)d)[i]) * 0x01000193; return h; }
static GLuint Shader(GLenum t, const std::string &s) { GLuint x = glCreateShader(t); const char *p = s.c_str(); glShaderSource(x, 1, &p, 0); glCompileShader(x);
    GLint ok; glGetShaderiv(x, GL_COMPILE_STATUS, &ok); if (!ok) { char b[2000]; glGetShaderInfoLog(x, 2000, 0, b); printf("ROW compile error %s\n", b); } return x; }
static GLuint gVertex; static bool gLinked;
static GLuint Program(const std::string &v, const std::string &f, const char *capture = nullptr) {
    GLuint p = glCreateProgram(); gVertex = Shader(GL_VERTEX_SHADER, v); glAttachShader(p, gVertex); glAttachShader(p, Shader(GL_FRAGMENT_SHADER, f));
    if (capture) glTransformFeedbackVaryings(p, 1, &capture, GL_SEPARATE_ATTRIBS);
    glBindAttribLocation(p, 0, "p"); glLinkProgram(p); GLint ok; glGetProgramiv(p, GL_LINK_STATUS, &ok); gLinked = ok;
    if (!ok) { char b[8000]; glGetProgramInfoLog(p, 8000, 0, b); printf("ROW link error %s\n", b); } glUseProgram(p); return p; }
static void Points(const std::vector<float> &v) { GLuint b; glGenBuffers(1, &b); glBindBuffer(GL_ARRAY_BUFFER, b); glBufferData(GL_ARRAY_BUFFER, v.size() * 4, v.data(), GL_STATIC_DRAW);
    glEnableVertexAttribArray(0); glVertexAttribPointer(0, 2, GL_FLOAT, 0, 0, 0); }
static void Draw(GLenum mode, const std::vector<float> &v) { Points(v); glDrawArrays(mode, 0, (GLsizei)v.size() / 2); }
struct Target { const char *name; GLuint draw = 0, read = 0; int samples = 0; };
static Target Make(const char *name, bool own, int samples) { Target t{name}; t.samples = samples; if (!own) return t;
    GLuint r[4]; glGenRenderbuffers(4, r); glGenFramebuffers(1, &t.draw); glBindFramebuffer(GL_FRAMEBUFFER, t.draw);
    glBindRenderbuffer(GL_RENDERBUFFER, r[0]); glRenderbufferStorageMultisample(GL_RENDERBUFFER, samples, GL_RGBA8, W, H); glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, r[0]);
    glBindRenderbuffer(GL_RENDERBUFFER, r[1]); glRenderbufferStorageMultisample(GL_RENDERBUFFER, samples, GL_DEPTH24_STENCIL8, W, H); glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, r[1]);
    if (samples) { glGenFramebuffers(1, &t.read); glBindFramebuffer(GL_FRAMEBUFFER, t.read); glBindRenderbuffer(GL_RENDERBUFFER, r[2]); glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, W, H); glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, r[2]); }
    else t.read = t.draw;
    glBindFramebuffer(GL_FRAMEBUFFER, t.draw); if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) printf("ROW framebuffer incomplete %s\n", name); return t; }
static void Begin(const Target &t) { glBindFramebuffer(GL_FRAMEBUFFER, t.draw); glViewport(0, 0, W, H); glClearColor(0, 0, 0, 0); glClearDepthf(1); glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT); }
static std::vector<uint8_t> Read(const Target &t) { if (t.read != t.draw) { glBindFramebuffer(GL_READ_FRAMEBUFFER, t.draw); glBindFramebuffer(GL_DRAW_FRAMEBUFFER, t.read); glBlitFramebuffer(0, 0, W, H, 0, 0, W, H, GL_COLOR_BUFFER_BIT, GL_NEAREST); }
    glBindFramebuffer(GL_FRAMEBUFFER, t.read); std::vector<uint8_t> p(W * H * 4); glReadPixels(0, 0, W, H, GL_RGBA, GL_UNSIGNED_BYTE, p.data()); GLenum e = glGetError(); if (e) printf("ROW gl error %x at %s\n", e, t.name); return p; }
int main(int c, char **v) {
    setvbuf(stdout, 0, _IONBF, 0);
    std::string api = c > 1 ? v[1] : "metal";
    EGLint type = api == "metal" ? EGL_PLATFORM_ANGLE_TYPE_METAL_ANGLE : api == "vulkan" ? EGL_PLATFORM_ANGLE_TYPE_VULKAN_ANGLE : api == "d3d11" ? EGL_PLATFORM_ANGLE_TYPE_D3D11_ANGLE : EGL_PLATFORM_ANGLE_TYPE_OPENGLES_ANGLE;
    std::vector<EGLint> a = {EGL_PLATFORM_ANGLE_TYPE_ANGLE, type};
    if (api == "vulkan") a.insert(a.end(), {EGL_PLATFORM_ANGLE_DEVICE_TYPE_ANGLE, EGL_PLATFORM_ANGLE_DEVICE_TYPE_SWIFTSHADER_ANGLE});
    if (api == "d3d11") a.insert(a.end(), {EGL_PLATFORM_ANGLE_DEVICE_TYPE_ANGLE, EGL_PLATFORM_ANGLE_DEVICE_TYPE_D3D_WARP_ANGLE});
    if (api == "gl") a.insert(a.end(), {EGL_PLATFORM_ANGLE_DEVICE_TYPE_ANGLE, EGL_PLATFORM_ANGLE_DEVICE_TYPE_EGL_ANGLE});
    if (getenv("SURFACELESS")) a.insert(a.end(), {EGL_PLATFORM_ANGLE_NATIVE_PLATFORM_TYPE_ANGLE, EGL_PLATFORM_SURFACELESS_MESA});
    a.push_back(EGL_NONE);
    EGLDisplay d = eglGetPlatformDisplayEXT(EGL_PLATFORM_ANGLE_ANGLE, (void *)(intptr_t)EGL_DEFAULT_DISPLAY, a.data());
    angle::PlatformMethods *methods = nullptr;
    auto get = (angle::GetDisplayPlatformFunc)eglGetProcAddress("ANGLEGetDisplayPlatform");
    if (!get) { printf("no ANGLEGetDisplayPlatform\n"); return 1; }
    if (!get(d, angle::g_PlatformMethodNames, angle::g_NumPlatformMethods, nullptr, &methods)) { printf("ROW no platform\n"); return 1; }
    methods->getProfileIntegerCapV1 = Cap;
    if (!eglInitialize(d, 0, 0)) { printf("ROW no display %x\n", eglGetError()); return 1; }
    const EGLint ca[] = {EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_DEPTH_SIZE, 24, EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT, EGL_NONE};
    EGLConfig cfg; EGLint n = 0; eglChooseConfig(d, ca, &cfg, 1, &n); if (!n) { printf("ROW no config\n"); return 1; }
    const EGLint sa[] = {EGL_WIDTH, W, EGL_HEIGHT, H, EGL_NONE}; EGLSurface s = eglCreatePbufferSurface(d, cfg, sa);
    const bool web = !getenv("NOT_WEBGL");
    const EGLint xa[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_CONTEXT_WEBGL_COMPATIBILITY_ANGLE, web, EGL_NONE};
    EGLContext x = eglCreateContext(d, cfg, 0, xa); if (!x || !eglMakeCurrent(d, s, s, x)) { printf("ROW no context %x\n", eglGetError()); return 1; }
    printf("ROW renderer %s\n", glGetString(GL_RENDERER));
    const std::string VERTEX = "attribute vec2 p; varying vec2 u; void main() { u = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }",
        COPY = "precision highp float; varying vec2 u; uniform sampler2D s; void main() { gl_FragColor = texture2D(s, u); }",
        COLOURS = "precision mediump float; varying vec2 u; void main() { gl_FragColor = vec4(u, 0., 1.); }", FLAT = "void main() { gl_FragColor = vec4(1., .4, .2, 1.); }",
        COORD = "precision highp float; varying vec2 u; void main() { gl_FragColor = vec4(gl_FragCoord.xy / 255., fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43.75), 1.); }";
    int64_t seed = 7; std::vector<uint8_t> pic(W * H * 4); for (size_t i = 0; i < pic.size(); i++) pic[i] = i % 4 == 3 ? 255 : (uint8_t)((seed = (seed * 1103515245 + 12345) & 0x7fffffff) >> 16);
    GLuint tex; glGenTextures(1, &tex); glBindTexture(GL_TEXTURE_2D, tex); glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, W, H, 0, GL_RGBA, GL_UNSIGNED_BYTE, pic.data());
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    const std::vector<float> QUAD = {-1, -1, 1, -1, -1, 1, 1, 1}, BIG = {-1, -1, 3, -1, -1, 3}, RECT = {-.5, -.5, .5, -.5, -.5, .5, .5, .5}, TRI = {-.2f, -.9f, .4f, -.26f, 0, .7321f}, WIDE = {-1, -1, 1, -1, 0, 1};
    const Target targets[] = {Make("screen", false, 0), Make("fbo", true, 0), Make("fbo4x", true, 4)};
    const GLuint copy = Program(VERTEX, COPY), colours = Program(VERTEX, COLOURS), flat = Program(VERTEX, FLAT), coord = Program(VERTEX, COORD);
    for (const Target &t : targets) {
        for (GLint filter : {GL_NEAREST, GL_LINEAR}) for (int big : {0, 1}) { Begin(t); glUseProgram(copy); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter); glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
            Draw(big ? GL_TRIANGLES : GL_TRIANGLE_STRIP, big ? BIG : QUAD); auto p = Read(t); int off = 0; for (size_t i = 0; i < p.size(); i++) off += p[i] != pic[i];
            printf("ROW same %s copy %s %s: %d\n", t.name, big ? "triangle" : "quad", filter == GL_LINEAR ? "LINEAR" : "NEAREST", off); }
        { Begin(t); glUseProgram(flat); Draw(GL_TRIANGLE_STRIP, RECT); auto p = Read(t); int off = 0;
          for (int y = 0; y < H; y++) for (int q = 0; q < W; q++) { bool in = q >= 40 && q < 120 && y >= 24 && y < 72; const uint8_t *e = &p[(y * W + q) * 4]; off += e[0] != (in ? 255 : 0) || e[1] != (in ? 102 : 0) || e[3] != (in ? 255 : 0); }
          printf("ROW same %s whole pixels: %d\n", t.name, off); }
        { Begin(t); glUseProgram(coord); Draw(GL_TRIANGLE_STRIP, QUAD); auto p = Read(t); printf("ROW hash %s gl_FragCoord: %08x\n", t.name, Hash(p.data(), p.size())); }
        for (int w : {0, 1}) { Begin(t); glUseProgram(colours); Draw(GL_TRIANGLES, w ? WIDE : TRI); auto p = Read(t); printf("ROW vary %s %s: %08x\n", t.name, w ? "wide triangle" : "triangle", Hash(p.data(), p.size())); }
        { // the same viewport drawn at two places: the shapes are equal
          Begin(t); glUseProgram(colours); glViewport(0, 0, 64, 64); Draw(GL_TRIANGLES, TRI); glViewport(80, 16, 64, 64); Draw(GL_TRIANGLES, TRI); auto p = Read(t); int off = 0;
          for (int y = 0; y < 64; y++) for (int q = 0; q < 64; q++) off += memcmp(&p[(y * W + q) * 4], &p[((y + 16) * W + q + 80) * 4], 4) != 0; printf("ROW same %s two viewports: %d\n", t.name, off); }
        auto place = [](std::vector<float> v) { for (size_t i = 0; i < v.size(); i++) v[i] = v[i] / (i % 2 ? H : W) * 2 - 1; return v; };
        auto box = [](float l, float b, float r, float q) { return std::vector<float>{l, b, r, b, l, q, l, q, r, b, r, q}; };
        auto both = [](std::vector<float> x, const std::vector<float> &y) { x.insert(x.end(), y.begin(), y.end()); return x; };
        std::vector<float> tiles; for (int i = 0; i < 8; i++) tiles = both(tiles, box(i % 4 * 40, i / 4 * 48, i % 4 * 40 + 40, i / 4 * 48 + 48));
        { Begin(t); glUseProgram(copy); Draw(GL_TRIANGLES, place(tiles)); auto p = Read(t); int off = 0; for (size_t i = 0; i < p.size(); i++) off += p[i] != pic[i]; printf("ROW same %s tiles LINEAR: %d\n", t.name, off); }
        for (auto &[name, points] : std::vector<std::pair<const char *, std::vector<float>>>{{"part of a picture", box(37, 21, 101, 69)}, {"half pixels", box(20.5, 10.5, 90.5, 60.5)}, {"diagonals", {16, 16, 80, 16, 16, 80, 90, 90, 150, 90, 90, 30}}}) {
            Begin(t); glUseProgram(name[0] == 'p' ? copy : name[0] == 'h' ? colours : flat); Draw(GL_TRIANGLES, place(points)); auto p = Read(t); printf("ROW hash %s %s: %08x\n", t.name, name, Hash(p.data(), p.size())); }
        { Begin(t); glUseProgram(flat); std::vector<float> v; for (int k : {0, 1}) for (float q : {3.3f, 2.71f, 40.62f, 9.12f, 17.9f, 37.45f, 17.9f, 37.45f, 40.62f, 9.12f, 44.2f, 44.9f}) v.push_back(q + (k ? (v.size() % 2 ? 41 : 78) : (v.size() % 2 ? 3 : 5)));
          Draw(GL_TRIANGLES, place(v)); auto p = Read(t); int off = 0; for (int y = 0; y < 48; y++) off += memcmp(&p[((y + 3) * W + 5) * 4], &p[((y + 41) * W + 78) * 4], 48 * 4) != 0; printf("ROW same %s one shape at two places: %d\n", t.name, off); }
        const std::vector<float> LINES = {-.9f, -.7f, .8f, -.7f, 0, .5f}; std::vector<float> fan = {0, 0}; for (int i = 0; i < 40; i++) { fan.push_back(.5f * cosf(i / 6.f)); fan.push_back(.5f * sinf(i / 6.f)); }
        const uint16_t index[] = {0, 1, 2};
        auto shot = [&](int k) { glUseProgram(colours); if (k == 0) Draw(GL_LINE_LOOP, LINES); if (k == 1) Draw(GL_TRIANGLE_FAN, fan); if (k == 2) { Points(TRI); glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, 0); GLuint e; glGenBuffers(1, &e); glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, e); glBufferData(GL_ELEMENT_ARRAY_BUFFER, 6, index, GL_STATIC_DRAW); glDrawElements(GL_TRIANGLE_FAN, 3, GL_UNSIGNED_SHORT, 0); } if (k == 3) Draw(GL_LINE_STRIP, TRI); if (k == 4) glDrawArraysInstanced(GL_TRIANGLES, 0, 3, 1); };
        for (auto &[name, k] : std::vector<std::pair<const char *, int>>{{"line loop", 0}, {"fan", 1}, {"indexed triangle", 2}, {"line strip", 3}}) { Begin(t); shot(k); auto p = Read(t); printf("ROW vary %s %s: %08x\n", t.name, name, Hash(p.data(), p.size())); }
        { // one triangle after many, with one program and one viewport, is the picture of the triangle alone, and the other way round
          Begin(t); glUseProgram(colours); Draw(GL_TRIANGLES, TRI); auto tri = Read(t); Begin(t); glUseProgram(colours); Draw(GL_TRIANGLE_FAN, fan); auto many = Read(t);
          Begin(t); glUseProgram(colours); Draw(GL_TRIANGLE_FAN, fan); glClear(GL_COLOR_BUFFER_BIT); Draw(GL_TRIANGLES, TRI); auto after = Read(t); Begin(t); glUseProgram(colours); Draw(GL_TRIANGLES, TRI); glClear(GL_COLOR_BUFFER_BIT); Draw(GL_TRIANGLE_FAN, fan); auto again = Read(t);
          printf("ROW same %s one triangle after many: %d\n", t.name, (tri != after) + (many != again)); }
        if (t.draw) { // a second pass with depth EQUAL draws every pixel of the first
          Begin(t); glEnable(GL_DEPTH_TEST); glDepthFunc(GL_LESS); glUseProgram(colours); Draw(GL_TRIANGLES, TRI); auto one = Read(t); glBindFramebuffer(GL_FRAMEBUFFER, t.draw); glClearColor(0, 0, 0, 0); glClear(GL_COLOR_BUFFER_BIT); glDepthFunc(GL_EQUAL); glUseProgram(flat); Draw(GL_TRIANGLES, TRI); glDisable(GL_DEPTH_TEST);
          auto two = Read(t); int off = 0; for (size_t i = 3; i < one.size(); i += 4) off += (one[i] != 0) != (two[i] != 0); printf("ROW same %s depth equal: %d\n", t.name, off); }
    }
    { GLuint p = Program(VERTEX, COPY); GLint u; glGetProgramiv(p, GL_ACTIVE_UNIFORMS, &u); printf("ROW same uniforms: %d\n", u - 1);
      if (web) glRequestExtensionANGLE("GL_ANGLE_translated_shader_source"); std::string text(200000, 0); GLsizei l = 0; glGetTranslatedShaderSourceANGLE(gVertex, 200000, &l, &text[0]); text.resize(strlen(text.c_str())); printf("ROW hash translated text: %08x length %zu error %x\n", Hash(text.data(), text.size()), text.size(), glGetError());
      if (const char *f = getenv("TEXT")) { FILE *o = fopen(f, "w"); fwrite(text.data(), 1, text.size(), o); fclose(o); } }
    { GLint m; glGetIntegerv(GL_MAX_VERTEX_UNIFORM_VECTORS, &m); std::string q = std::to_string(m); Program("attribute vec2 p; varying vec2 u; uniform vec4 a[" + q + "]; void main() { u = p; vec4 t = vec4(0.); for (int i = 0; i < " + q + "; i++) t += a[i]; gl_Position = vec4(p, 0., 1.) + t; }", COLOURS); printf("ROW same all %s uniforms link: %d\n", q.c_str(), !gLinked); }
    { // gl_Position in transform feedback is what the shader wrote, and the picture is the same as without it
      const std::string V3 = "#version 300 es\nin vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }", F3 = "#version 300 es\nprecision mediump float; out vec4 c; void main() { c = vec4(1.); }";
      const Target &t = targets[1]; Begin(t); Program(V3, F3); Draw(GL_TRIANGLES, TRI); auto plain = Read(t); Begin(t); Program(V3, F3, "gl_Position"); GLuint f, b; glGenTransformFeedbacks(1, &f); glBindTransformFeedback(GL_TRANSFORM_FEEDBACK, f); glGenBuffers(1, &b);
      glBindBufferBase(GL_TRANSFORM_FEEDBACK_BUFFER, 0, b); glBufferData(GL_TRANSFORM_FEEDBACK_BUFFER, 48, 0, GL_STREAM_READ); Points(TRI); glBeginTransformFeedback(GL_TRIANGLES); glDrawArrays(GL_TRIANGLES, 0, 3); glEndTransformFeedback();
      const float *m = (const float *)glMapBufferRange(GL_TRANSFORM_FEEDBACK_BUFFER, 0, 48, GL_MAP_READ_BIT); int off = m ? 0 : 99; if (m) for (int i = 0; i < 6; i++) off += m[(i >> 1) * 4 + i % 2] != TRI[i]; printf("ROW same captured gl_Position: %d\n", off); glUnmapBuffer(GL_TRANSFORM_FEEDBACK_BUFFER);
      glBindTransformFeedback(GL_TRANSFORM_FEEDBACK, 0); auto got = Read(t); int px = 0; for (size_t i = 0; i < got.size(); i += 4) px += memcmp(&got[i], &plain[i], 4) != 0; printf("ROW info picture with capture differs: %d\n", px); }
    printf("ROW same gl errors: %d\n", (int)glGetError()); return 0;
}
