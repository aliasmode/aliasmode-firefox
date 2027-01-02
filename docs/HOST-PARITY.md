# Host parity: a Windows identity on a Linux host

The Linux build is meant to pass for Firefox on the OS it claims. Measured
against stock Firefox on Windows 10, Windows 11 and Linux, some answers still came from
the host. This lists each one, what a page reads, and how it is closed.

| Tell (before) | What the page read | Fix | Where |
|---|---|---|---|
| Math from the host's libm | `Math.sin/cos/tan/pow` differ from Windows 11 in the last bit (beta.40 against stock Firefox 158 on Windows 11 25H2: sin 345, cos 458, tan 753 of 33,386 inputs, about 1% of a million random ones; pow 10 of 27,249 and 398 of a million random) | the algorithms the Windows CRT uses (`javascript.options.use_ucrt_math`): for pow, Arm's optimized-routines pow (128-entry log table, 256-entry exp table, FMA in the log step), which Windows 11 24H2 and later ship; for sin/cos/tan, Cody-Waite and Payne-Hanek reduction with AMD LibM's kernels, and the CRT's NaN for an infinite argument. Tables generated from their definitions (`browser/scripts/gen-ucrt-math-tables.py`); checked bit for bit against outputs recorded from `ucrtbase.dll` (`browser/tests/ucrt-math/`) and from Windows Firefox | `windows-crt-math.patch`, launcher |
| The NaN of `Infinity % 2` | the C library's: that of Windows gives it the sign of the first number, that of macOS never the sign bit, glibc on x86-64 always | the rule of the claimed system, by the same preferences as its `Math.pow` | `zzz-identity-pow.patch` |
| `Math.pow` of a macOS or Linux identity | the host's `pow`: 3,000 powers `((i + 1) * 0.000317 + 0.0001) ** 7.3` have one SHA-256 on Linux and another on macOS and Windows | glibc's and Apple's algorithms (`javascript.options.pow_library`: 1 and 2), compared with the real libraries on 10 million powers each; an Intel Mac's library differs in one of about 100,000 ordinary powers and is not copied | `zzz-identity-pow.patch`, `browser/additions/js/src/builtin/IdentityPow.*`, launcher |
| Math of CSS, colors, SVG, DOMMatrix, canvas and pointer events | the host's C library: with a Windows identity on macOS, 40% of `new DOMMatrix().skewX(x)`, 7% of `rotate(x)`, 20% of the CSS `cos()` of large numbers, 12% of `rotateFromVector(x, y)` and two of three `lab()` colors had another last bit than stock Windows, one of 130 SVG arcs had another length with a macOS identity on Linux, one of 50 SVG blurs below 2 px had other weights (`expf()`), and one of four lossy JPEG XL pictures had other pixels: the decoder calls `powf()` and `cbrtf()` | the algorithms of the three C libraries (`ClaimedMath`), compared with the real ones on a million numbers each, for macOS with those of macOS 15; a few results of `tanf`, `expf`, `logf` and `powf` still differ (at most 6 in 10,000) | `zzz-identity-math.patch`, `browser/additions/camoucfg/ClaimedMath*` |
| Pictures with a color profile of a Windows identity | they are converted for the display. Firefox on Windows takes the sRGB file that Windows names for a display without a profile, and on Linux and macOS its own sRGB. The colorants of the two are rounded in another way: the Display P3 color (102, 219, 155) is (11, 222, 149) on a canvas of Windows and (10, 222, 149) elsewhere | the numbers of Windows' file on every computer, so a profile of the host's display does not show either | `zzz-identity-display-profile.patch` |
| ASTC textures of a macOS identity | `WEBGL_compressed_texture_astc` was listed, but on a card without the format (most of a PC) `compressedTexImage2D` raised INVALID_ENUM and drew black | the browser decodes the blocks, to the same bytes as an Apple chip: it keeps twelve bits of a plain value and eight of an sRGB one | `zzz-identity-astc.patch`, `browser/additions/dom/canvas/AstcDecoder.*` |
| The graphics library under WebGL | a canvas without alpha and an RGB8 renderbuffer read as RGBA in a Linux identity on Windows and macOS, where desktop OpenGL reads RGB; a Windows or macOS identity on Linux had sample counts for `DEPTH_STENCIL`, which ANGLE does not list; on Windows the remarks of Direct3D's compiler stood in the log of a good shader or program of every identity; a Linux identity with an NVIDIA card began with Mesa's stencil masks | each is the claimed OS's or the stated card's. The order in which a program lists its uniforms stays that of this computer's driver, and a Windows identity elsewhere has no remarks of Direct3D's compiler | `webgl-stated-limits.patch` |
| Letters of a Windows or Linux identity on another system | Linux: on a Mac the edge of a box that covers 1/16 of a pixel had 7 of 255 in black text and 69 in white, where FreeType gives 16 for both; on Windows it had 0, and only quarters of a pixel. Windows: 15 different covers on a Mac and edges moved by hints on Linux, where stock has 54, 108 and 164 in black and 118, 174 and 217 in white | Skia fills the outlines. Linux: with the exact area, as FreeType does, and without a table for the colour of the text; the light hints of FreeType, which move the tops of letters, are not copied. Windows: with the samples of DirectWrite, 4 by 4 of a pixel and 6 by 5 for coloured edges, and the table of `gfx.font_rendering.cleartype_params.gamma` and `.enhanced_contrast` (1800 and 50 unless they are set). Straight and most curved letters have the pixels of stock; some curves of turned text differ by a few samples, and the instructions of a font run by the rules of FreeType on Linux and not at all on a Mac. Small bitmaps of a font are drawn by the host | `zzz-identity-text-outlines.patch` |
| Letters of a macOS identity | FreeType and DirectWrite fill an outline as it is: on a canvas a word at 13 px had 213 pixels of ink where Firefox on a Mac has 252, outlined text was 34% heavier, and the tops of small letters stood between pixels | Skia draws the outlines by the rules of Core Graphics: a part that runs the wrong way, as an accent of Helvetica Neue does, is turned, the lines and the pieces of curves move out by 0.58% of the size, the empty part of each pixel is squared, and "o" and "X" of 7 to 18 px end on whole pixels. Filled letters differ from a Mac's by 0.04% of their ink on average, turned ones by 0.2% and outlined ones not at all. A letter of more than 2 megapixels, or with too many lines, which only a broken web font has, stays as the system draws it | `zzz-identity-text-macos.patch` |
| GTK keyboard | Ctrl+Up in `<textarea>` moved up a line (Windows: line start); Alt+Backspace no undo; Shift+Delete with nothing selected did nothing; Ctrl+/ selected all; AltGr `keyCode` 225 (Windows: 18); Ctrl+Backspace on a rich-text selection deleted only the selection | `input:windowsKeyboard`: Windows' shortcut tables replace GTK's text bindings (native and the ones synthesized events get), AltGr reports Alt, Windows' caret style in HTML editors. Launch-wide; set it `false` to keep Linux behaviour. The tables, text bindings and AltGr are GTK code, so on a macOS host only the caret style changes | `windows-keyboard.patch`, launcher |
| Linux behaviour defaults | middle click pastes the primary selection, double-click selects no trailing space, instant fullscreen, GTK scrollbar clicks | Windows' defaults (`windowsBehaviourPrefs` in `launcher-constants.json`). Measured on stock Windows: `middlemouse.paste`, `general.autoScroll`, `eat_space_to_next_word`, the fullscreen transition. From Firefox 158's `all.js`, `firefox.js` and `StaticPrefList.yaml` only: `middlemouse.scrollbarPosition`, `ui.scrollToClick`, `slider.snapMultiplier`, `click_and_hold_track` | launcher |
| Scrollbars from the host theme | a Windows 10 identity's classic scrollbars 12 px (GTK's); stock Windows 17 px | Windows' non-native scrollbars (`widget.non-native-theme.scrollbar.style` 4 or 5, following `ui.useOverlayScrollbars`) at Windows' size | launcher |
| Time of a refused connection | a fetch or WebSocket to a closed port of the computer failed after 1 to 15 ms; on stock Windows after 2,005 ms, and after 2,255 ms for a WebSocket to `localhost`, which Firefox tries again after 250 ms. Windows asks a port that refuses four more times, each 500 ms after the answer, a server elsewhere too (75 ms away: 2,390 ms) | the socket of a Windows identity keeps the refusal for as long; on Windows an identity of another OS has a closed port of the computer reported at once; `localhost` always has both addresses | `zzz-identity-refused-connections.patch` |
| Time of the user's input | moves, keys and wheel notches carried the time of the host, to the millisecond, where Firefox on Windows has runs of its 15.625 ms tick only. Scripted input stood on the tick already. The keydown and the keypress of one key have one time on Windows and macOS, and 18 of 36 were 1 to 6 ms apart on Linux | input of the user stands on the same tick, and both events of a key have the time of the native one; on Windows an identity of another OS gets the current time, a macOS one the same for both events of a key | `input-timestamp-tick.patch`, `zzz-identity-wheel.patch` |
| Right click and `detail` | the menu came with the press on Linux and macOS and after the release on Windows; `detail` of `contextmenu` is 1, on macOS 0; `detail` of a move is 0, on Windows the click count while the mouse is within 3 pixels of its last release | as on the claimed OS. `ui.context_menus.after_mouseup` (the app sets it) chooses the time on Linux and macOS, Firefox on Windows does not read it | `zzz-identity-right-click.patch` |
| Num Lock | on a computer with Num Lock on, every event of the mouse and the keyboard told so (`getModifierState('NumLock')`), also in a macOS identity; a Mac has no such lock | in a macOS identity it is on for the keys of the number pad and the arrows only, its key is `Clear` and Alt is AltGraph too, as in Firefox on a Mac; on a Mac the identities of other systems have it on for the number pad | `zzz-identity-command-key.patch` |
| AltGraph | the key right of the space bar is AltGraph in many layouts of Windows and Linux, and a macOS identity had it too (`key` AltGraph, `keyCode` 225); a Mac has a second Option key there | in a macOS identity it is `Alt`, 18, and the Alt and AltGraph modifiers go together, as with Option on a Mac | `zzz-identity-command-key.patch` |
| Wheel with Shift | macOS turns a notch of the wheel sideways before Firefox gets it, so a page reads `deltaX`; on Windows and Linux it reads `deltaY`, and Firefox scrolls sideways itself. Every identity read what its host gives | as on the claimed OS; the page scrolls sideways in both cases | `zzz-identity-wheel.patch` |
| Firefox's own style sheets | `html.css` and `forms.css` have rules for one OS, and the build's decided: `font-variant-east-asian` of `rt` and `rtc` is `normal` on Windows and `ruby` elsewhere, `scrollbar-width` of a list box is `thin` on macOS and `auto` elsewhere | `-moz-platform` is the claimed OS in a page's document, and that of the build in the browser's own | `zzz-identity-style-sheets.patch` |
| Function names in media errors | `MediaError.message` names the C++ function that gave up on a file as the compiler of the build writes it: `static … mozilla::MP4Metadata::Metadata(ByteStream *)` on Linux and macOS, `static … __cdecl mozilla::MP4Metadata::Metadata(ByteStream *)` on Windows, and `(void)` for no arguments. One damaged file was enough | the name is written as on the OS a page is told; all 448 names that the Linux and the Windows build share come out as in the other one | `zzz-identity-function-names.patch` |
| FFmpeg on a Windows computer with an ARM64 processor | Windows emulates the x64 build there, and the sandbox of a content process kept `mozavutil.dll` and `mozavcodec.dll` away from it, as in Mozilla's x64 build: an AnalyserNode answered -Infinity, a PeriodicWave was silent, `VideoEncoder.isConfigSupported()` was false for every codec, and a page of a macOS identity ended at its first AudioContext | both are loaded before the sandbox is lowered, as in the RDD process | `windows-arm64-media-libraries.patch` |
| The small window of a video in a headless browser on Windows | Firefox wrote the window's icon into an object of another class there, as Mozilla's build does: after one to eight `requestPictureInPicture()` of a page the browser stopped, with every identity | a headless window gets no icon | `headless-window-icon.patch` |
| Depth of a page's calls on macOS | macOS keeps the environment on top of the stack from where the JavaScript quota counts: the `CAMOU_` variables took 25 KB of it, and a small function called itself 28,980 times where stock Firefox gets to 29,366, another number for each configuration | their length is added to the quota | `call-depth-without-config.patch` |
| Native line endings from the build | `new Blob(["a\nb"], {endings: "native"}).size` was 3 on the Linux build claiming Windows (stock Windows 159: 4, i.e. `"a\r\nb"`); `Selection.toString()` across `<p>x</p><p>y</p>` gave `"x\n\ny"` where Windows gives `"x\r\n\r\ny"` | both answered from the OS the page's context presents instead of `NS_LINEBREAK`; a Linux build claiming Windows reports CRLF, and a Windows build claiming macOS or Linux reports LF | `zz-native-line-endings.patch` |
| WebAuthn capabilities from the build | `PublicKeyCredential.getClientCapabilities()` answered `extension:largeBlob`, `hybridTransport`, `passkeyPlatformAuthenticator` and `userVerifyingPlatformAuthenticator` as false on a Linux build claiming Windows or macOS, where stock on those OSes answers true, and `extension:credentialProtectionPolicy` and `extension:enforceCredentialProtectionPolicy` as true on it claiming macOS, where stock answers false (daijro/camoufox#1124) | those six answered from the OS the page's context presents (`NavigatorManager::GetSpoofedOS()`) instead of the build's, and as the build does when no identity is presented; the other 11 keys unchanged | `webauthn-client-capabilities.patch` |
| Add-ons told of the build and the host | `browser.runtime.getBrowserInfo()` answered "AliasMode", "163.0b7-beta.43" and this build's own ID, `getPlatformInfo()` the computer's system, `linux` with a Windows identity, and `management.getSelf()` the install type `sideload` for an add-on that the app put into the profile. None needs a permission, and wallets, password managers and ad blockers call them. A popup of an add-on, as a wallet opens it to ask for a signature, had the identity's window size | Firefox, Mozilla, the plain version and that release's build ID (`make build` takes it from `pgo-profiles.json`); the system of `navigator.platform` and the processor of `general.cpu_identity`; `normal`, as from addons.mozilla.org; a window without a toolbar keeps the size it was asked for | `addon-runtime-info.patch`, `scripts/pgo.py`, `CamoufoxWindow.sys.mjs` |
| Motion sensors of a Windows computer | a laptop that folds to a tablet gave `devicemotion` its accelerometer's readings without a question: the same tilt in every profile, and in an identity whose Firefox reads no sensor. Linux and macOS builds have none | the Windows build has none either, as most Windows computers | `zz-no-motion-sensor.patch` |
| Window places under Wayland | Wayland tells no program where its window is and lets none move it: every window of a Windows identity was at 18,23 and of a macOS identity at 26,48, a pop-up of Windows at -8,-31, `moveTo` did nothing, and the frame was 3 px too high. Under X11 too the window manager chose where a pop-up stands that names no place, beyond the claimed screen on a large monitor | a page reads a window where it was last asked to be, inside the claimed available area, and its frame counts the real border of each side. A pop-up that names no place stands 22 px beside its opener, and one that names no size is as large, as on Windows and macOS | `zzz-identity-window-place.patch`, `zzz-identity-window-frame.patch` |
| A pop-up on a screen larger than the claimed one | right after `window.open('', '', 'width=9999,height=9999')` it was as large as the real screen, also for an identity of the computer's own system; `resizeTo(9999, 9999)` gave two `resize` events, the first with twice the size of the real screen; and one that names no place stood anywhere on the real screen under X11. Of another system's identity it read -1,-20 beside its place until the window manager had drawn its frame, and the largest one was 2x14 px larger than the available area | the claimed available area is the limit from the first moment on, with the frame of the claimed system inside it. A page can make its pop-up twice as large as that area, with one `resize` event, as in stock; one that the person makes larger is brought back. Without a place it stands 22 px beside its opener, or at the top of the area if it would cross the bottom, where the claimed screen is smaller than the real one or another system is claimed. Not changed: beside a frame drawn by the window manager that is wider than the claimed one, some window managers keep the pop-up 1 px further in | `zzz-identity-window-place.patch`, `CamoufoxWindow.sys.mjs`; guards `popup-window-size`, `window-geometry` |
| A second monitor | `screen.left` and `screen.top` were 0 on every monitor, while `screenX` counts from the corner of the first one, as in stock: on a monitor to the right of it a window stood outside of its own screen. Under X11 a first monitor that is smaller than the claimed screen was moved to 0,0, over the one beside it. A pop-up was compared with the first monitor's part of the claimed screen: on another monitor it stopped at the edge of the real screen, and of a macOS identity it was the smallest window the system allows. A Mac's menu bar was counted from the top of the first monitor | the screen, with the menu bar and the edges for a pop-up, starts where the window's monitor does and keeps the claimed size; `availLeft` and `availTop` stay 0 there, as in stock | `zz-stock-cost-parity.patch` (`nsScreen::GetRect()`), `virtual-display-claimed-screen.patch`, `zzz-identity-window-frame.patch`, `zzz-identity-window-place.patch`; guard `window-geometry` |
| A page that is zoomed before it first reads its window | the claimed available area was compared at the zoom of the page: at 200 % a normal window counted as maximized and read that frame, and under Wayland it was at -4,-3 | the area is taken without the zoom | `zzz-identity-window-frame.patch`; guard `window-geometry` |
| Picture-in-picture windows | a page's own window (`documentPictureInPicture`) stood at the corner of the real screen, was up to 80 % of its size and read the frame of a window with tabs; a video's window was up to a quarter of the real screen high. The numbers were the same in every profile of a computer | both go by the claimed screen, and a page's own window has the frame of a pop-up of the claimed OS (16x80 on Windows, 0x69 on macOS, 0x41 on Linux) and opens again where the page last read it | `zzz-identity-window-pip.patch`, `zzz-identity-window-frame.patch` |
| HDR video | `(video-dynamic-range: high)` is true where the computer's screen shows HDR, as that of every MacBook with an Apple chip does: also in a Linux identity, where Firefox has no HDR, and in every Windows identity, where few computers have it on | an identity of another OS answers `standard`, one of the computer's own OS what Firefox does | `screen-spoofing.patch`; guard `identity-names-and-addresses` |
| Fonts of a Linux identity on another system | the keywords and the controls of CSS named "Ubuntu" at 14.6667px, which the fonts of Linux do not hold, so a text field was 167 px wide on Windows and 189 on macOS, where stock Firefox has 180 on Linux; `Arial`, `Courier New` and `Times New Roman` were the computer's own, also for `local()`; the height of a line, the ascent, the descent and the widths of a font and the box of a letter (`measureText()`, and by it the size of a formula) were those of DirectWrite or Core Text | "Sans" at 13.3333px, which GTK names where no desktop sets a font; Arimo, Cousine and Tinos for the three names, and the generics `serif`, `sans-serif`, `monospace`, `math`, `Sans`, `Sans Serif` and `Mono` are found in quotes too, as fontconfig answers; the numbers of a font are made as FreeType and Firefox round them on Linux, and for its box a letter is hinted as FreeType's light mode does, by skrifa (`gfx/harfbuzz_glue/src/light_scaler.rs`): 10,824 boxes of 23 fonts at 12 sizes are those of stock Firefox on Linux, but for emoji below 1 px. The letters are not drawn with these hints | `zz-linux-identity-system-font.patch`, `zzz-identity-font-names.patch`, `zzz-identity-font-numbers.patch`; guard `linux-font-rules` |
| Fonts of a document that is not drawn | a canvas or `local()` in a frame with `display: none`, in a removed frame or in a document of `createHTMLDocument()` found every font of the computer, also with an identity of the host's own OS: such a document has no presentation, and the font list took it for the browser itself, which needs the computer's fonts | only the parent process counts as the browser itself | `font-hijacker.patch`, `web-font-lookups.patch`, `zzz-identity-font-names.patch`; guard `detached-window-stock-values` |
| Color depth of a frame that is not drawn | with an identity of 30 bits, `(color: 10)` matched in a frame with `display: none`; stock has 24 bits there, whatever the screen | the identity's depth counts where the document is drawn | `screen-spoofing.patch`; guard `detached-window-stock-values` |
| PlayReady | Firefox knows it on Windows, where it tells a page "Key system configuration is not supported", and elsewhere "Key system is unsupported": the text named the host | the key systems of Media Foundation go by the claimed OS | `zzz-identity-key-systems.patch`; guard `stock-parity-probes` |
| Maximize on a Linux desktop | on a screen larger than the claimed one the window did not go to the corner, and a second maximize did not bring back the window from before: GTK gives a window its old size later and refuses moves until then | the window is sized and placed after that | `CamoufoxWindow.sys.mjs` |
| Types of files and the frame of pasted HTML | the computer's: with a Windows identity on Linux `File.type` of a ZIP was `application/zip` (Firefox on Windows 11: `application/x-zip-compressed`), of a `.ts` file `text/vnd.trolltech.linguist`; pasted HTML came without the `<!--StartFragment-->` frame of Windows | a table of the claimed system's types in place of the question to the computer (`ClaimedFileTypes.h`, read from Windows 11, macOS 15 and a Linux computer); `paste` and `clipboard.read()` frame HTML as the claimed system does, and the clipboard itself stays | `zzz-identity-files-and-clipboard.patch`, guard `identity-files-and-clipboard` |

These apply only when the identity claims Windows and the host is not Windows;
on a Windows host the build already behaves this way. Every default yields to a
value the caller sets. Native line endings and the WebAuthn capabilities are
the exceptions in that they are answered from the presented OS in both
directions: a macOS or Linux identity reports LF even on a Windows host, and
its six capability keys are its own OS's on any build.

They are the browser's, not a context's: prefs and launch config set from the
OS the browser was launched with. On a browser launched as Windows, a context
created with `NewContext(os="macos")` still has Windows' math, keyboard,
behaviour and native line endings; on a browser launched as Linux, a Windows
context has Linux's. The WebAuthn capabilities differ: they follow each
context's own presented OS, so a Linux context on a Windows-launched browser
answers the six keys as Linux does, beside its own `navigator.platform`.
`NewContext` does not refuse that, because a launch without `os` draws its OS
from fpgen's mix, and a refusal would then come and go with the draw. Launch
with the `os` whose behaviour the contexts need, or one browser per OS.

## AltGr: what is left

On Windows, AltGr is Ctrl+Alt to the OS. Pressing it sends a ControlLeft
`WM_KEYDOWN` before the AltRight one (Firefox's `widget/windows/KeyboardLayout.cpp`
says so), so stock Firefox on Windows fires a `keydown` with `code`
`ControlLeft`, `key` `Control` and `ctrlKey` true, then one with `code`
`AltRight`, `key` `AltGraph` and `keyCode` 18. While AltGr is down on a layout
that has it, Firefox's `ModifierKeyState` sets only the AltGraph modifier, so
the AltGraph events and the characters typed with it carry `ctrlKey` and
`altKey` false, as they do here. (Chromium on Windows reports them true; Firefox
does not.)

This build fires the AltRight event with Windows' `keyCode` (18) but not the
ControlLeft events before and after it. Adding them means dispatching extra key
events from GTK's `KeymapWrapper`, which `GetDOMKeyCodeFromKeyPairs` cannot do,
and their order on release (ControlLeft before or after AltRight) has to be
recorded on Windows first. So a page that listens for the ControlLeft keydown
around AltGr can still tell. Pages see this only from a keyboard layout with
AltGr; a US layout has none.

## Reference data for the math

Both references were recorded on Windows; neither can be produced on Linux.
They come from one machine: Windows 11 25H2 (build 26200.9711) on an Intel
i9-11900H, which has FMA3, so the CRT takes its FMA3 paths.

- `browser/tests/ucrt-math/expected.u64.xz` is what `ucrtbase.dll`
  10.0.26100.9711 returns for every input in `inputs.py`, written by
  `record.py` with its provenance in `provenance.json`. It depends only on the
  CRT, not on Firefox.
- `browser/tests/playwright/patches/assets/windows-crt-math.json` is what stock
  Firefox 158.0 (the release build from archive.mozilla.org) returned on that
  machine for a sample of those inputs, cold, JIT-hot and constant-folded,
  written by `record_firefox.py`. The three paths agreed on every input;
  `check.py` checks that the sample is the one `record_firefox.py` draws and
  that each result there that comes from the CRT equals `expected.u64.xz`'s.

Every other `Math` function (exp, log and their variants, the inverse and
hyperbolic trig functions, cbrt, sqrt, atan2, hypot) uses fdlibm on Windows as
it does here; on 200,000 random inputs each, and on all three paths, they
matched stock Windows Firefox 158 bit for bit without any change.

Windows 10 and Windows 11 before 24H2 ship an older `ucrtbase.dll` (10.0.22621
and earlier) whose pow is AMD LibM's, not Arm's. Its results differ from the
24H2 pow in about 0.2% of the inputs in `inputs.py` (52 of 27,249). This build
returns the 24H2 results, so against a Windows 10 identity those pow results
are the newer Windows'. sin, cos and tan are the same in both.

Re-record on the pinned Firefox version when an update touches SpiderMonkey's
sin, cos, tan or `ecmaPow`, the JIT's paths to them, or constant folding, and
on a new Windows build when its `ucrtbase.dll` changes.

## CPU vendor: the estimate instructions in Skia and libopus

Unlike the rows above, this one is about the CPU, not the OS, and applies on
every host OS. Skia's raster pipeline uses RCPPS and RSQRTPS, x86's
reciprocal and reciprocal-square-root estimates, for the non-separable and
dodge/burn blend modes, perspective and matrix inversion. Both are specified
only to a relative error of 1.5 * 2^-12, and Intel and AMD meet that with
different tables, so a canvas drawn with those operations reads back
differently on the two vendors.

Measured over all 2^32 inputs (`browser/tests/cpu-estimates/`): an Intel Core
i7-12700H (Linux) and an i9-11900H (Windows 11) give the same bits; a Ryzen 7
9850X3D (Zen 5) and a Threadripper 7970X (Zen 4), both Linux, give the same
bits; Intel and AMD differ. Intel's rcp depends on the top 11 mantissa bits and
its rsqrt on the top 10, AMD's on 12 for both.

Stock Firefox 159.0, a 96x64 canvas with a gradient over a gradient, hashed
from `getImageData`: on the i9-11900H (Windows) and the Ryzen 9850X3D (Linux),
`source-over`, `multiply`, `screen` and `soft-light` agree, while `color-dodge`,
`color-burn`, `hue`, `saturation`, `color` and `luminosity` differ. The guard
`browser/tests/playwright/patches/cpu-vendor-estimates.py` carries this probe
and both vendors' values.

libopus's PVQ search (`celt/x86/vq_sse2.c`, the encoder) uses the same two
instructions, so an Opus stream encoded by the page also names the vendor:
WebCodecs' `AudioEncoder` (Opus, 64 kbit/s, mono, one second of a fixed
signal) gives one byte stream on the i7-12700H and the i9-11900H and another on
the Ryzen 9850X3D and the Threadripper 7970X (Firefox 158). MediaRecorder and
WebRTC encode with the same code. Decoding does not use the estimates.

`cpu-vendor-estimates.patch` adds `general.cpu_identity` (0 host, 1 Intel,
2 AMD, 3 ARM64). When it names the other x86 vendor, the two Skia functions compute
the estimate from the recorded table (`SkCpuEstimates.h`,
`SkCpuEstimateTables.h`, generated by `browser/scripts/gen-cpu-estimate-tables.py`)
lane by lane instead of with the instruction. libopus is linked into
libgkcodecs, which cannot read prefs, so Gecko hands it the same table
(`opus_mozilla_set_cpu_estimates`, `media/libopus/include/opus_cpu_estimates.h`)
just before it creates an encoder, in `OpusTrackEncoder` (MediaRecorder),
`FFmpegAudioEncoder` (WebCodecs) and WebRTC's `opus_interface.cc`. The emulation gives the other
vendor's bits for every input, special values included; `check.py` proves it
against the native instruction on the host's vendor and against the recorded
hashes for the other. When it names the host's
vendor, or is 0, Skia runs unchanged.

The launcher sets the pref from `cpu:arch` and `cpu:manufacturer`, which the
`cpu` option sets and the identity otherwise draws: ARM for an Apple GPU,
Intel for an Intel iGPU or any x86 Mac, AMD for a
Radeon APU's graphics, Intel for a hardwareConcurrency of 10, 14, 18, 22 or 28
(no AMD CPU reports those; Intel's hybrids do, e.g. the Core Ultra 5 125H's
18), and otherwise 81.4% Intel, the Intel share among x86
CPUs in Firefox's hardware report (data.firefox.com, week of 2026-11-02:
Intel 76.86%, AMD 17.61%, Apple 5.04%). The report has no per-OS split;
Steam's survey puts AMD far higher, so the share is a choice, kept in
`launcher-constants.json` as `x86IntelShare`.

On an Apple M4, stock Firefox 159 gives other values than x86-64 for every
Web Audio node, every canvas composite operation (source-over included, not
only the estimate-based ones), drawImage, filters and paths, the Opus and VP9
streams, the default NaN's sign bit (ARM's is positive), and 9 of 11
WebAssembly relaxed SIMD operations, under macOS and under Linux alike; Math,
DOMMatrix and layout agree with x86 on the same OS. With
`general.cpu_identity` 3 an x86-64 build computes what Firefox's aarch64 build
computes:

- Skia runs its NEON raster pipeline and blend kernels, executed lane for lane
  in C++ (`SkOpts_neonemu.cpp`, `SkNeonEmu.h`, `SkArmEstimates.h`).
- Web Audio mixes with the NEON engine (`AudioNodeEngineNeonEmu.cpp`), and its
  FFT runs ffvpx's aarch64 transform codelets (`tx_float_neonemu.c`). After
  an overflow in the FFT the signs of the NaNs are not those of an ARM CPU.
- libopus runs its aarch64 CELT kernels and NEON inverse MDCT
  (`celt_neonemu.c`, `celt_tx_neonemu.c`), for encoding and decoding.
- The JIT, the interpreter and WebAssembly make positive NaNs
  (`zzz-identity-processor.patch`), and wasm relaxed SIMD gives ARMv8's lanes
  (`JS::SetEmulateArm64`).
- The colors of a picture with a color profile, and of every AVIF and JPEG XL, are
  rounded as in the NEON code of `gfx/qcms`, and the JPEG XL decoder multiplies
  and adds in one step also in vectors of 128 bits.
- libvpx is built realtime-only for Linux and Windows arm64 (not macOS), which
  gives VP9 another bitstream and rejects VP8 with lookahead.
  `media.libvpx.realtime_only` makes that a runtime switch; the launcher sets
  it for an ARM Windows or Linux identity. libvpx's NEON code is otherwise
  bit-exact with x86.

The two translated ARM sources are generated from Firefox's aarch64 assembly by
`browser/scripts/a64toc.py`. The guard `cpu-vendor-estimates` runs the CPU probe
(`browser/tests/cpu-probe/`) with an ARM identity and compares every key on
which stock x86-64 and ARM64 Linux differ.

With `general.cpu_identity` 1 or 2, an aarch64 build computes what the
x86-64 build computes on an AVX2 and FMA core of that vendor:

- The x86 code paths are compiled for aarch64 against
  `third_party/simde/x86emu`, which stands in for `<immintrin.h>`: SIMDe's
  SSE, AVX2 and FMA intrinsics, with x86's negative default NaN, its NaN
  operand order and its out-of-range conversions (`x86emu.h`). Skia runs its
  SSE2, SSSE3 and AVX2 raster pipeline and blend kernels
  (`SkOpts_X86EmuTarget.h`, the `*_x86emu.cpp` files), with the vendor's
  estimate tables as on x86-64.
- Web Audio mixes as its SSE4.2 engine does, on NEON registers with the
  product rounded before each add (`AudioNodeEngineX86Emu.cpp`); the speex
  resampler runs its SSE path, and libopus its SSE CELT float kernels
  (`celt_x86emu.c`).
- ffvpx's FFT runs its x86-64 AVX2 and FMA3 assembly, translated to C
  (`tx_float_x86emu.c`) by `browser/scripts/x86toc.py`.
- `gfx/qcms` rounds the colors of a picture as its SSE2 and AVX code does.
- The JIT and the interpreter make x86's negative default NaN (Math
  functions and constant folding included), and wasm relaxed SIMD gives the
  lanes SpiderMonkey's x64 backend gives (`JS::SetEmulateX86`).

What this does not cover:

- WebGL. Shaders run on the host's GPU or llvmpipe; an ARM identity on Linux
  claims llvmpipe, since no Linux ARM GPU is recorded yet.
- hardwareConcurrency and other CPU-shaped values do not yet follow the vendor.
- JPEG XL on an aarch64 build with an x86 identity: the smallest transforms still
  multiply and add in one step, which shows in one of 27 lossy pictures.
