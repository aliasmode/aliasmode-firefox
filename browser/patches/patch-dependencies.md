# Patch Dependencies

Quick reference for the shared infrastructure patches build on. `scripts/patch.py`
applies every `patches/**/*.patch` in order of file name, so the
`playwright/0-*` and `playwright/1-*` patches go first and the rest follow
alphabetically. Each patch is generated against a tree with every earlier one
applied, and many hunks use an earlier patch's lines as context, so they apply
only in that order. The dependencies below are the ones a patch needs to
compile.

## camoucfg (MaskConfig)

`additions/camoucfg/MaskConfig.hpp` reads the spoofing config (`CAMOU_CONFIG` /
`camoufox.cfg`) through `MaskConfig::GetBool()`, `GetString()`, `GetUint32()`
and friends. `GetBool()` is false for an unset key; `GetOptionalBool()` is for
the rare caller that must tell unset from false. `SpoofedOSFor()` is the one
reading of a `navigator.platform` as an OS. `GetSpoofedOS()` is the launch's,
for process-wide decisions only (`font-hijacker.patch`'s bundled fonts, the
WebRTC host socket's port range in `webrtc-ip-spoofing.patch`); anything a page
can observe asks `NavigatorManager::GetSpoofedOS()` (`navigator-spoofing.patch`)
for its own context's OS, which is that context's `navigator.platform` when it
set one and the launch's otherwise.
`scripts/copy-additions.sh` copies it into the source tree before any patch
applies. A patch that calls MaskConfig from a directory whose `moz.build` does
not already see `/camoucfg` must add `LOCAL_INCLUDES += ["/camoucfg"]` itself.

Config keys are declared in `settings/properties.json`; a key a patch reads must
be listed there.

### Patches that read config

| Patch | Config keys |
|-------|-------------|
| `audio-context-spoofing.patch` | `AudioContext:sampleRate`, `AudioContext:outputLatency`, `AudioContext:maxChannelCount` |
| `chromeutil.patch` | `debug` |
| `fingerprint-injection.patch` | `navigator.*`, `screen.*`, `window.*` |
| `font-hijacker.patch` | `fonts`, `navigator.platform` |
| `font-system-fonts-css2.patch` | `navigator.platform`, `window.devicePixelRatio` |
| `force-default-pointer.patch` | `navigator.maxTouchPoints` |
| `geolocation-spoofing.patch` | `geolocation:*` |
| `locale-spoofing.patch` | `locale:*`, `navigator.language` |
| `media-codec-spoofing.patch` | `media:spoof_codecs` (bypasses `PDMFactory::Supports()` in `MP4Decoder`/`MatroskaDecoder` so `canPlayType()`/`isTypeSupported()` don't leak system codec libraries, and answers `decodingInfo()` to match) |
| `media-device-spoofing.patch` | `mediaDevices:*` |
| `navigator-spoofing.patch` | `navigator.*` |
| `network-patches.patch` | `headers.*`, `navigator.userAgent`, `network:ipv4Only` (`localhost` keeps both its addresses, as on a computer without an IPv6 network) |
| `no-css-animations.patch` | `instantAnimations` |
| `screen-spoofing.patch` | `screen.*`; `(video-dynamic-range)` is `standard` for an identity of another OS |
| `system-ui-font-spoofing.patch` | `navigator.platform` |
| `timezone-spoofing.patch` | `timezone` |
| `touchscreen-fingerprint-spoofing.patch` | `navigator.maxTouchPoints` |
| `virtual-display-claimed-screen.patch` | `screen.width`, `screen.height`, `screen.avail*` (the X screen reports the claimed screen when it is smaller) |
| `pointer-lock-unadjusted.patch` | `navigator.platform` (the document's context's, through `NavigatorManager::GetSpoofedOS()`) |
| `voice-spoofing.patch` | `voices`, `voices:speechd`, `voices:blockIfNotDefined` |
| `webauthn-client-capabilities.patch` | the presenting context's OS via `NavigatorManager::GetSpoofedOS()` (no config key) |
| `webauthn-uvpaa-macos.patch` | `navigator.platform` (the window's context's, through `NavigatorManager::GetSpoofedOS()`) |
| `webgl-spoofing.patch` | `webGl:*`, `webGl2:*`, and the claimed OS (`MaskConfig::ClaimedOS`: with one, `WEBGL_provoking_vertex` works on Linux, where stock leaves it out) |
| `webrtc-ip-spoofing.patch` | `webrtc:ipv4`, `webrtc:ipv6`, `navigator.platform` |
| `windows-keyboard.patch` | `input:windowsKeyboard` (launch-wide: the shortcut tables and GTK's key handling are process-level) |
| `zz-stock-cost-parity.patch` | `navigator.hardwareConcurrency`, `navigator.maxTouchPoints`, `screen.*` (re-orders the getters above so stock's work runs first) |

To regenerate the list: `grep -l 'MaskConfig::' patches/*.patch`.

### AliasMode patches

AliasMode carries these on top of the Camoufox series. Each rebase applies the
series, fixes rejects and runs the guards. The `zz-` ones sort after the
upstream patches because their context is the fully patched tree.

| Patch | Config keys and dependencies |
|-------|------------------------------|
| `canvas-profile-raster.patch` | `aliasmode:canvasSeed` (adds `gfx/2d/ProfileRaster.{h,cpp}`, and `SkProfileText.h` to Skia's `src/core`). The rasterizer of 2D canvas content is the profile's own. Text: some pixels on the curved parts of a glyph have one step of cover more or less; a step is the font rasterizer's own, one of the 16 or 8 samples DirectWrite takes of a pixel, one of 255 with FreeType and Core Text. Paths drawn on the GPU: a cover moves by up to 0.35 of an 8-bit step before it is rounded to one. Rectangles, gradients, images, data a page wrote, the straight edges of glyphs, and every path drawn in software are as every machine draws them. Nothing changes when a page reads a canvas, so every way to read it returns the same pixels. With a seed, the canvas placeholder targets (`CanvasImageExtractionPrompt`, `CanvasExtractionBeforeUserInputIsBlocked`, `CanvasExtractionFromThirdPartiesIsBlocked`) are off, so one canvas scheme runs per profile. It replaced a variation of the pixels that readback returned, which also changed gradients, straight edges and flat colours that every machine draws alike) |
| `zz-webgl-geometry-per-profile.patch` | `aliasmode:canvasSeed`, `aliasmode:exactGeometry` (a vertex lands up to 1/8 pixel from where the shader puts it, by the profile's own amounts, added to the translated vertex shader where the context runs. The move depends on where in its pixel the vertex lies and is none on whole pixels and centre lines, so copies, tiles, sprites and computation are exact; lines, and one triangle that has its vertex buffers for itself, move by their place in the viewport instead, as fingerprint pages draw those on whole pixels. In a viewport under 64 pixels a vertex moves less, in proportion. Readback is untouched. Needs `canvas-profile-raster.patch` for the seed. It replaced a variation of the pixels `readPixels` returned, which changed data a page knew and which a read into a pixel buffer went round. With the second key every vertex stays in its place) |
| `zz-webgpu-geometry-per-profile.patch` | `aliasmode:canvasSeed`, `aliasmode:exactGeometry` (the same move of a vertex for WebGPU, with the same amounts, `VertexPlacement()` of `canvas-profile-raster.patch`. wgpu-core adds it to the vertex shaders after validation and gives them the size of the viewport and the kind of the draw as immediate data, which pages do not have. `scripts/patch.py` empties the crate's `.cargo-checksum.json`, because cargo refuses changed files) |
| `zzz-webgpu-clock-per-start.patch` | any key (with a profile, the timestamps of WebGPU count as if the computer had run for another time in each start, `ComputerAge()`. wgpu-core adds the difference in the shader that turns the steps of a GPU's clock into nanoseconds; needs `canvas-profile-raster.patch` and `zz-webgpu-geometry-per-profile.patch`) |
| `zzz-clock-offset.patch` | `clock:offset` (milliseconds the profile's clock is ahead of the computer's, may be negative; durations, timers and time zones stay. `camoucfg/ClockOffset.h` reads the key from the environment itself, as NSPR and SpiderMonkey cannot use MaskConfig. The three clocks of Firefox add it: `PR_Now()`, `PRMJ_Now()` and libwebrtc's `TimeUTCMicros()`; certificate validity, license requests, NTLM and the track IDs of WebM recordings take `PR_Now()`. A file of the disk gets it where a page reads its time, in `FileBlobImpl` and for a `file:` page in `Document`; the cache takes it off again where it compares with files. Code of ours that needs the time of day calls one of the three, not the system) |
| `glyph-advance-noise.patch` | `aliasmode:textSeed` (per font, keyed by the font's PostScript name) |
| `font-pack-dir.patch` | `aliasmode:fontsDir` (a font pack directory activated with the bundled `fonts/`; needs `font-hijacker.patch`) |
| `zz-linux-identity-host-generics.patch` | `navigator.platform` (on a Linux host, fontconfig's families for a Linux identity's CSS generics, their names in quotes and the default font are not filtered by `fonts`; needs `font-hijacker.patch`, `system-ui-font-spoofing.patch` and `web-font-lookups.patch`) |
| `zz-linux-identity-system-font.patch` | `navigator.platform` (a Linux identity's CSS system-font keywords, form controls and `system-ui` take the GTK font of a Linux host when `fonts` has it, else GTK's own default; needs `font-system-fonts-css2.patch`, `system-ui-font-spoofing.patch` and `zz-linux-identity-host-generics.patch`) |
| `macos-font-pack-gpu.patch` | (macOS: a process-scoped font, from `fonts/` or `aliasmode:fontsDir`, goes to the GPU process as data) |
| `web-font-lookups.patch` | (hides dot-prefixed families from pages; needs `font-hijacker.patch`) |
| `zz-network-closed-loopback-ports.patch` | `aliasmode:closedLoopbackPorts` (ports and `a-b` ranges, comma separated, that a page finds closed on loopback; adds `netwerk/base/ClosedLoopbackPorts.{h,cpp}`. The parent process holds one port on 127.0.0.1 and [::1] as the local port of a connected socket, which every system refuses at once (macOS never answers on a port that is only bound), and a direct connection a page starts to a listed loopback port goes there: HTTP(S) and WebSocket in `nsHttpChannel::BeginConnect`, preconnects in `nsHttpHandler::SpeculativeConnectInternal`, TURN and ICE over TCP in `WebrtcTCPSocket`. The browser's own loads, extensions, local files, the driver and pages served from loopback are untouched; needs `webrtc-proxy-no-udp.patch` for its `WebrtcTCPSocket` context) |
| `webgl-stated-limits.patch` | `webGl:parameters`, `webGl2:parameters` (read where the WebGL context runs, so a stated limit binds; takes the limits it binds out of `webgl-spoofing.patch`'s table, except the uniform and varying vectors and the texel offsets, so `getParameter` reports the bound value and a shader has it as its constant; a program that uses more does not link, with ANGLE's log, and a shader with more uniform blocks does not compile; sample counts and the viewport are the stated GPU's on every host), and the claimed OS (`MaskConfig::ClaimedOS`: no texture cap of macOS or of Intel on Linux; the read format of three colours, for which the check in `third_party/angle` lets `RGB` pass; the sample counts of `DEPTH_STENCIL`; no remarks of this computer's driver on a good shader or program); `zz-webgl-geometry-per-profile.patch` changes `WebGLShader.cpp` after it |
| `focus-events-stock.patch` | (no key; Playwright's focus events in an inactive window only with the pref `aliasmode.focus.emulate_active_window`) |
| `tab-layout-repair.patch` | (CustomizableUI migration step 29) |
| `mac-dock-badge-size.patch` | (no key; a Dock badge image at least 512 px wide covers the whole Dock tile. `CamoufoxWindow.sys.mjs` draws `aliasmode:windowBadge` in one) |
| `zz-no-bare-relaunch.patch` | any key (with a profile, the computer does not start the program again: no pin and relaunch from the taskbar of Windows, no start by macOS or a Linux session manager after a sign-in, no Handoff of the page to other devices. `camoufox.cfg` turns off what Firefox has a pref for) |
| `zz-audio-fingerprint-manager.patch` | `audio:seed` (AliasMode's copy of the Camoufox patch upstream dropped in 159) |
| `zz-audio-noise-on-copy.patch` | `audio:seed` (needs `zz-audio-fingerprint-manager.patch`) |
| `zz-gzip-identity-os.patch` | `navigator.platform` (the launch's OS is the one in the header of what `CompressionStream` writes as gzip) |
| `linux-own-avcodec.patch` | (no key; on Linux without the system's FFmpeg, AAC, H.264 and HEVC and the H.264 encoder come from `libaliasmode-avcodec.so` beside libxul, which `scripts/build-avcodec.sh` builds for the package) |
| `zz-native-line-endings.patch` | `navigator.platform` (the line break a page reads as native is its context's OS's, CRLF for Windows and LF for macOS and Linux, where stock writes the build's `NS_LINEBREAK`: Blob and File with endings `native`, in windows and workers, `Selection.toString()`, `XMLSerializer` and `XMLHttpRequest.send(document)`, and a dragged selection's or node's text. A copy to the clipboard keeps the host's, because a paste reaches a page with LF on every OS (Windows converts it back on read); needs `navigator-spoofing.patch`'s `NavigatorManager::GetSpoofedOS`) |
| `zz-window-menu-bar.patch` | `navigator.platform` (a macOS identity off a Mac reads its windows below the menu bar; needs `zz-stock-cost-parity.patch`'s `nsScreen::CamouSpoofed`) |
| `zzz-webrtc-port-sequence.patch` | `navigator.platform` (a Windows identity binds WebRTC ports in sequence; on a Windows host behind a proxy the port is a name that `UDPSocketParent` puts the real one behind; on every host it lets a socket behind a proxy reach only the others of this browser; needs `MaskConfig::NextEphemeralPort`) |
| `zzzz-webrtc-exit-network.patch` | `webrtc:ipv4`, `webrtc:ipv6`, `aliasmode:webrtcFakeIce` (what WebRTC's sockets show of the exit's network behind a proxy; needs `webrtc-proxy-no-udp.patch`) |
| `zzz-identity-font-names.patch` | `navigator.platform`, `aliasmode:fontsDir` (names, faces, weights and default font of the claimed OS; needs `font-pack-dir.patch`) |
| `zzz-identity-font-numbers.patch` | `navigator.platform` (font metrics, simulated bold, glyph boxes and the character table of a font by the rules of the claimed OS; the boxes of a Linux identity come from `browser/additions/gfx/harfbuzz_glue/src/light_scaler.rs`, for which the patch gives `harfbuzz_glue` the crate `skrifa` of Firefox's tree; needs `zzz-identity-font-names.patch`) |
| `zzz-identity-fonts-fallback.patch` | `navigator.platform` (fallback fonts per script, character and style as on the claimed OS; on a Linux host a Linux identity keeps the host's, which `fonts` does not filter; needs `zzz-identity-font-names.patch` and `zz-linux-identity-host-generics.patch`) |
| `zzz-identity-text-outlines.patch` | `navigator.platform` (how the letters of a Windows or Linux identity on another system are filled; the gamma and contrast of Windows are `gfx.font_rendering.cleartype_params.*` prefs; needs `canvas-profile-raster.patch`, `zzz-identity-text-edges.patch` and `zzz-identity-text-macos.patch`, whose lines it fills) |
| `zzz-identity-window-frame.patch` | `navigator.platform` (the invisible border of a Windows window in `outerWidth`, `screenX` and the rest, and a pop-up that names no size or place has them from its opener; needs `zz-window-menu-bar.patch`) |
| `zzz-identity-window-pip.patch` | `screen.width/height` and `screen.avail*` (the place and the largest size of a page's picture-in-picture windows; needs `zzz-identity-window-frame.patch`, which gives them their title bar) |
| `zzz-identity-window-place.patch` | `navigator.platform` (under Wayland a page of a Windows or macOS identity reads a window where it was last asked to be, as Wayland tells no window its place; adds `nsIWidget::GetAskedPlace`), `screen.width/height` and `screen.avail*` (the limit for the size and the place of a pop-up, for `CamoufoxWindow.sys.mjs` too, which asks `ChromeUtils.camouMissingFrame` and reads the size a page asked for from the `pagesize` attribute of its browser). Needs `zzz-identity-window-frame.patch` and `chromeutil.patch` |
| `zzz-identity-names-and-addresses.patch` | `navigator.platform` (which file names a page may use in its private file system, "file:///c:" and the hosts of smb: and sftp:, and what WebGL calls a valid program: Firefox compiles each for one system. Adds `netwerk/base/AddressRules.{h,cpp}`; the parent process keeps the rules of this computer; needs `zz-network-closed-loopback-ports.patch` for `/camoucfg` in `netwerk/base/moz.build`) |
| `zzz-identity-astc.patch` | `webGl:supportedExtensions`, `webGl2:supportedExtensions` (where the WebGL context runs: with `WEBGL_compressed_texture_astc` in the list and no ASTC in the card, the three uploads give the card decoded RGBA8 pixels, and a macOS identity has both profiles; adds `dom/canvas/AstcDecoder.{h,cpp}`; needs `webgl-spoofing.patch` for the list and `webgl-stated-limits.patch` for `MaskConfig` in `WebGLContextValidate.cpp`) |
| `zzz-identity-pow.patch` | `javascript.options.pow_library` pref (`Math.pow` of a macOS or Linux identity on another system: Firefox takes it from the C library. Adds `js/src/builtin/IdentityPow.{h,cpp}`; needs `windows-crt-math.patch` for the place in `Math.cpp` and for the tables of Arm's logarithm). With it and `javascript.options.use_ucrt_math` also the sign of the NaN of `Infinity % 2`; needs `cpu-vendor-estimates.patch` for that place |
| `zzz-identity-math.patch` | `navigator.platform` (the last bit of `sin()`, `tan()` and the others in CSS, colors, SVG, DOMMatrix, canvas and pointer events, of `expf()` in small blurs, and of `powf()` and `cbrtf()` in the decoder of JPEG XL, as the C library of the claimed OS has it. Adds `camoucfg/ClaimedMath*.{h,cpp}` and `servo/components/style/claimed_math.rs`; needs `windows-crt-math.patch` for the functions of Windows) |
| `zzz-identity-refused-connections.patch` | `navigator.platform` (how late a page learns that a port refuses a connection: the four retries of Windows on Linux and macOS, none for a port of the computer on Windows; `localhost` with both its addresses for an identity of another OS, whatever the hosts file says; needs `network-patches.patch` for the connect call and for `/camoucfg` in `netwerk/dns/moz.build`, and `zz-network-closed-loopback-ports.patch` for it in `netwerk/base/moz.build`) |
| `zzz-identity-function-names.patch` | `navigator.platform` (how `MediaError.message` writes the name of a C++ function; needs `audio-context-spoofing.patch` for `/camoucfg` in `dom/media/moz.build`) |
| `zzz-identity-display-profile.patch` | `navigator.platform` (a Windows identity converts pictures with a color profile for the sRGB file of Windows; needs `font-hijacker.patch` for `/camoucfg` in `gfx/thebes/moz.build`) |
| `zzz-identity-access-key.patch` | `navigator.platform` (`accessKeyLabel`) |
| `zzz-identity-key-systems.patch` | `navigator.platform` (PlayReady is known as on the claimed OS) |
| `zzz-identity-command-key.patch` | `navigator.platform` (the user's command key is the one of the claimed OS in key, mouse and touch events, and Num Lock and AltGraph are) |
| `zzz-identity-wheel.patch` | `navigator.platform` (`wheelDelta` of a notch of the wheel, its lines on a Mac, and `deltaX` or `deltaY` with Shift) |
| `zzz-identity-style-sheets.patch` | `navigator.platform` (`-moz-platform` in a page's document: the rules for one OS in Firefox's own style sheets) |
| `zzz-identity-files-and-clipboard.patch` | `navigator.platform` (the type of a chosen file, and the form of pasted HTML) |
| `zzz-identity-mac-emoji.patch` | `navigator.platform` (pictures and widths of Apple's emoji in a macOS identity) |
| `zzz-identity-processor.patch` | the claimed processor and `navigator.hardwareConcurrency` (the sign of a NaN in WebAssembly, and whether a call encodes its video smoothly; needs `cpu-vendor-estimates.patch`) |
| `zzz-identity-shader-text.patch` | `navigator.platform` (the language of `getTranslatedShaderSource()`) |
| `zzz-identity-right-click.patch` | `navigator.platform` (when the menu of a right click comes, and `detail` of its event and of a move) |

### Includes another patch provides

Some patches call MaskConfig from a file or directory that an earlier patch
already set up, and do not add the include or `LOCAL_INCLUDES` themselves:

| Patch | Relies on |
|-------|-----------|
| `force-default-pointer.patch` | `screen-spoofing.patch` for `MaskConfig.hpp` in `layout/style/nsMediaFeatures.cpp`; `font-hijacker.patch` for `/camoucfg` in `layout/style/moz.build` |
| `media-device-spoofing.patch` | `audio-context-spoofing.patch` for `/camoucfg` in `dom/media/moz.build` |
| `system-ui-font-spoofing.patch` | `font-hijacker.patch` for `MaskConfig.hpp` in `gfx/thebes/gfxPlatformFontList.cpp` and `/camoucfg` in `gfx/thebes/moz.build` |
| `touchscreen-fingerprint-spoofing.patch` | `navigator-spoofing.patch` for `MaskConfig.hpp` in `dom/base/Navigator.cpp` |
| `font-list-spoofing.patch` | `anti-font-fingerprinting.patch` for `gfxFontGroup::mUserContextId` |
| `timezone-spoofing.patch`, `webrtc-ip-spoofing.patch` | `audio-fingerprint-manager.patch` for `RoverfoxStorageManager.h` in `dom/base/nsGlobalWindowInner.cpp` |
| `font-system-fonts-css2.patch`, `pointer-lock-unadjusted.patch`, `system-ui-font-spoofing.patch`, `webauthn-client-capabilities.patch`, `webauthn-uvpaa-macos.patch`, `webrtc-ip-spoofing.patch`, `zz-stock-cost-parity.patch` | `navigator-spoofing.patch` for `NavigatorManager::GetSpoofedOS()` |
| `webauthn-uvpaa-macos.patch` | `webauthn-client-capabilities.patch` for `/camoucfg` in `dom/webauthn/moz.build` |
| `per-context-http-user-agent.patch` | `navigator-spoofing.patch` for `NavigatorManager::GetUserAgent()` (exported as `mozilla/dom/NavigatorManager.h`); `cross-process-storage.patch` for reading the context's value in the parent and worker processes |
| `virtual-display-claimed-screen.patch`, `input-timestamp-tick.patch` | `windows-keyboard.patch` for `/camoucfg` in `widget/gtk/moz.build` |
| `zzz-identity-wheel.patch` | `input-timestamp-tick.patch` for `/camoucfg` in `widget/cocoa/moz.build`; `zzz-identity-command-key.patch` for `UIEvent::HasOtherCommandKey()` |
| `zzz-identity-style-sheets.patch` | `screen-spoofing.patch` and `force-default-pointer.patch` for the includes in `layout/style/nsMediaFeatures.cpp` |
| `zzz-identity-right-click.patch` | `zzz-identity-access-key.patch` and `input-timestamp-tick.patch` for `MaskConfig.hpp` in `dom/events/EventStateManager.cpp` and `widget/windows/nsWindow.cpp` |
| `zzz-identity-names-and-addresses.patch` | `webgl-stated-limits.patch` for `MaskConfig.hpp` in `dom/canvas/WebGLProgram.cpp` |
| `windows-keyboard.patch` | `touchscreen-fingerprint-spoofing.patch` for `/camoucfg` in `dom/events/moz.build` |
| `zz-stock-cost-parity.patch` | `cross-process-storage.patch` for `RoverfoxStorageManager::Generation()`; `screen-spoofing.patch` for `ScreenDimensionManager` in `dom/base/nsScreen.cpp` |

## RoverfoxStorageManager

Per-context values set from Playwright (WebRTC IP, timezone,
screen, navigator, WebGL, font list, voices, ...) are kept in
`RoverfoxStorageManager`, which `cross-process-storage.patch` adds under
`dom/base/` with its cross-process put/get IPC. Every content process reads it:
a context's documents can land in any of them, and only the first document
calls the setter. The same patch provides the guard and removal every setter
uses (`IsSetterOffered`, `MarkSetterUsed`, `RemoveSetter`), and
`window-setter-seal.patch` adds its seal check to `IsSetterOffered`.

`RoverfoxStorageManager::UserContextId()` is the one way a patch finds the
context a value is stored under: the principal of the node, document or window
at hand. A browsing context is not used, because a document created by
`document.implementation.createHTMLDocument()` or `DOMParser` has none, while it
shares its creator's principal. A value is stored only under its own context;
nothing writes a fallback copy under context 0.

## Driver input and the page's globals

- `input-coalescing-parity.patch` uses `mJugglerEventId` and the
  `juggler-mouse-event-hit-renderer` ack from `playwright/0-playwright.patch`.
  Its JS half is in `additions/juggler` (`MouseDispatch.sendQueuedMove`,
  `PageHandler.beforeDispatch`), and either half without the other wedges
  every move until the ack deadline.
- `drag-source-events.patch` extends the drag branch that
  `playwright/0-playwright.patch` adds to `nsContentUtils::SynthesizeMouseEvent`.
- `isolated-world-global-order.patch` stands alone. It recognises Juggler as
  the scripted caller (its `resource://gre/modules/juggler/` modules, and the
  sandboxes those modules create, whose location names them) and leaves the
  interfaces it creates undefined on the page's window until the page uses
  them. It edits `Codegen.py` (the window Xray's resolve on the window), so
  every generated binding rebuilds, and `BindingUtils.h`
  (`DoGetOrCreateDOMReflector`), which most of `dom/` includes.

## WebRTC behind a proxy

Behind a proxy no UDP leaves this host. Four patches, each on the lines of the
one before:

- `webrtc-ip-spoofing.patch` rewrites candidate, SDP and `getStats()` addresses
  to `webrtc:ipv4`/`ipv6`; it makes up host candidates when none reached the
  page, never a srflx. It also decides whether a page is behind a proxy
  (`ShouldForceProxy`): Juggler records each proxy it sets, which decides for a
  document with no HTTP channel, so a direct launch stays direct and a proxied
  one never gathers around its proxy.
- `webrtc-proxy-local-network.patch` keeps UDP host sockets behind a proxy and
  limits them to the local network (`NrSocketBase::RefusesDestination`).
- `webrtc-proxy-no-udp.patch` limits them to this host
  (`zzz-webrtc-port-sequence.patch`: to the sockets of this browser), keeps mDNS
  names in the browser, and leaves a srflx or relay address gathered through the proxy as it
  is, because a page's own server already saw it. A TURN connection over TCP
  resolves its proxy with the tab's load info, so Juggler's per-context proxy
  filter picks that context's proxy.
- `zzzz-webrtc-exit-network.patch` makes those sockets stand for the network of
  the proxy's exit (`NrExitUdpSocket`), so nICEr gathers and fails there as it
  does on the identity's own network. Only Google's public STUN servers answer
  there.

Since Firefox 163 ICE sockets live in the page's own process, on
`NrUdpSocketIpc`, and proxies are resolved in the parent.

## Backports

These patches carry upstream Firefox changes that `browser/upstream.sh`'s
version does not have yet. Drop each one when the Firefox it moves to ships
the change.

None at present.

## Playwright

Everything else is written against a tree that already has
`playwright/0-playwright.patch` and `playwright/1-leak-fixes.patch` applied.
