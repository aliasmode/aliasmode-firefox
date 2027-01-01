"""
Shared helpers for patch verification tests.
"""

import ipaddress
import socket
import struct
import threading
from contextlib import asynccontextmanager
from typing import Optional


@asynccontextmanager
async def launch_camoufox(os: str = "macos", headless: bool = True, **options):
    """
    Launch Camoufox with a random preset, and with `options` for AsyncCamoufox.

    Yields (page, fingerprint_config) — the config dict lets tests check
    what values were sent to the browser.
    """
    from camoufox.async_api import AsyncCamoufox
    from camoufox.fingerprints import generate_context_fingerprint, get_random_preset

    fp = generate_context_fingerprint(preset=get_random_preset(os=os))
    async with AsyncCamoufox(
        fingerprint_preset=fp["preset"],
        headless=headless,
        os=os,
        executable_path=str(resolve_binary()),
        **options,
    ) as browser:
        context = await browser.new_context(**fp["context_options"])
        await context.add_init_script(fp["init_script"])
        page = await context.new_page()
        await page.goto("about:blank")
        yield page, fp["config"]


# --- chrome-context inspection (Marionette) on a hidden display -----------------
#
# Some guards assert browser-UI state a page cannot read (a URL-bar label, a chrome
# overlay, the graphics decision log). They drive Marionette's chrome context.
# Marionette itself shows the remote-control cue, so these always run on a PRIVATE
# Xvfb display -- never on a real screen.

import contextlib
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple


def resolve_binary() -> Path:
    """The camoufox binary under test: `--binary <path>`, else the runner's
    CAMOUFOX_EXECUTABLE_PATH, else CAMOUFOX_BINARY, else the newest in-tree Linux
    build (never another target's objdir, which cannot execute here)."""
    if "--binary" in sys.argv:
        return Path(sys.argv[sys.argv.index("--binary") + 1]).resolve()
    for var in ("CAMOUFOX_EXECUTABLE_PATH", "CAMOUFOX_BINARY"):
        if os.environ.get(var):
            return Path(os.environ[var]).resolve()
    root = Path(__file__).resolve().parents[3]
    matches = sorted(root.glob("camoufox-*/obj-*-linux-gnu/dist/bin/aliasmode-bin"))
    if not matches:
        raise SystemExit("no camoufox binary: set CAMOUFOX_EXECUTABLE_PATH")
    return matches[-1]


def font_pack(os_name: str) -> Dict[str, Dict[str, str]]:
    """Launch options for the AliasMode font pack of an OS (docs/FONTS.md),
    as the app passes it: the folder in aliasmode:fontsDir, and the content
    sandbox allowed to read it. AliasMode packages carry no font sets, so a
    guard whose identity is another OS's needs the pack. CI unpacks the packs
    under ALIASMODE_FONT_PACKS (.github/workflows/tests.yml)."""
    root = os.environ.get("ALIASMODE_FONT_PACKS")
    pack = Path(root) / os_name if root else None
    if pack is None or not pack.is_dir():
        raise SystemExit(f"FAIL: no {os_name} font pack; set ALIASMODE_FONT_PACKS to the folder "
                         f"the packs are unpacked in (one subfolder per OS)")
    return font_folder(pack)


def font_folder(pack: Path) -> Dict[str, Dict[str, str]]:
    """Launch options for one folder of fonts, passed as a font pack is."""
    if sys.platform == "darwin":
        prefs = {"security.sandbox.content.mac.testing_read_path1": str(pack)}
    elif sys.platform == "win32":
        prefs = {"security.sandbox.content.read_path_whitelist": f"{pack},{pack}\\"}
    else:
        prefs = {"security.sandbox.content.read_path_whitelist": f"{pack}/"}
    return {"config": {"aliasmode:fontsDir": str(pack)}, "firefox_user_prefs": prefs}


# For table_font: the units of its em, its wide character, and the size of the bitmaps it can list.
UPEM = 256
WIDE = "\u6c34"
BITMAP_SIZE = 13


def table_font(names: dict, widths: list, east_asian: bool) -> bytes:
    """A TrueType font whose drawn glyphs are boxes."""
    box = struct.pack(">hhhhhHH4B4h4h", 1, 0, 0, 100, 200, 3, 0, 1, 1, 1, 1, 0, 100, 0, -100, 0, 0, 200, 0)
    glyphs = [box, b"", box, box]
    offsets = [0]
    for glyph in glyphs:
        offsets.append(offsets[-1] + len(glyph))
    strings, records = b"", b""
    for number, text in names.items():
        data = text.encode("utf-16-be")
        records += struct.pack(">6H", 3, 1, 0x409, number, len(data), len(strings))
        strings += data
    # The space, the digits and the letters, the wide character and the end.
    segments = [(0x20, 0x20, 1), (0x30, 0x7A, 2), (ord(WIDE), ord(WIDE), 3), (0xFFFF, 0xFFFF, 0)]
    count = len(segments)
    glyph_ids = [2] * (0x7A - 0x30 + 1)
    ends = [end for _, end, _ in segments]
    starts = [start for start, _, _ in segments]
    deltas = [0 if start == 0x30 else (glyph - start) & 0xFFFF for start, _, glyph in segments]
    ranges = [2 * (count - 1) if start == 0x30 else 0 for start in starts]
    subtable = struct.pack(f">4H{count}HH{count}H{count}H{count}H{len(glyph_ids)}H", 2 * count, 8, 2, 2 * count - 8,
                           *ends, 0, *starts, *deltas, *ranges, *glyph_ids)
    tables = {
        "OS/2": struct.pack(">Hh3H11h10s4I4s3H3h2H2I2h3H", 4, 128, 400, 5, 0, *[0] * 11, bytes(10), 1, 0, 0, 0, b"TEST",
                            0x40, 0x20, 0x7A, 200, -56, 0, 200, 56, 1 << 17 if east_asian else 1, 0, 100, 200, 0, 32, 1),
        "cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + struct.pack(">HHH", 4, len(subtable) + 6, 0) + subtable,
        "glyf": b"".join(glyphs),
        "head": struct.pack(">4I2H2Q4h2H3h", 0x10000, 0x10000, 0, 0x5F0F3CF5, 0, UPEM, 0, 0, 0, 0, 100, 200, 0, 8, 2, 1, 0),
        "hhea": struct.pack(">I3hH11hH", 0x10000, 200, -56, 0, max(widths), *[0] * 11, len(widths)),
        "hmtx": b"".join(struct.pack(">Hh", width, 0) for width in widths),
        "loca": struct.pack(f">{len(offsets)}I", *offsets),
        "maxp": struct.pack(">I14H", 0x10000, len(widths), 4, 1, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0),
        "name": struct.pack(">3H", 0, len(names), 6 + 12 * len(names)) + records + strings,
        "post": struct.pack(">IihhI4I", 0x30000, 0, -20, 10, 1, 0, 0, 0, 0),
    }
    if east_asian:
        # The place, the size and the number of its lists, no colour, 24 bytes of lines, the first
        # and the last glyph, the size twice, one bit, and that it is for horizontal text.
        tables["EBLC"] = struct.pack(">II", 0x20000, 1) + struct.pack(
            ">4I24s2H4B", 56, 0, 0, 0, bytes(24), 0, len(widths) - 1, BITMAP_SIZE, BITMAP_SIZE, 1, 1)
    header, body = struct.pack(">I4H", 0x10000, len(tables), 128, 3, 16 * len(tables) - 128), b""
    start = len(header) + 16 * len(tables)
    for tag, data in sorted(tables.items()):
        padded = data + bytes(-len(data) % 4)
        checksum = sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF
        header += tag.encode() + struct.pack(">3I", checksum, start + len(body), len(data))
        body += padded
    return header + body


def launch_kwargs(**overrides: Any) -> Dict[str, Any]:
    """Camoufox() kwargs for a guard: headless, on the binary under test."""
    return {"headless": True, "executable_path": str(resolve_binary()), **overrides}


def _forbid_installed_release() -> None:
    """A guard tests the binary under test, so anything that resolves the
    installed release instead fails here. Otherwise it passes against the
    release cached on a dev box and, on a runner with none, downloads one
    through the GitHub API, where an anonymous rate limit fails it (403)."""
    try:
        from camoufox import pkgman
    except ImportError:
        return

    def camoufox_path(*_args: Any, **_kwargs: Any) -> Path:
        raise RuntimeError(
            "a guard resolved the installed Camoufox release, not the binary "
            "under test: pass executable_path (launch_kwargs) or path=")

    pkgman.camoufox_path = camoufox_path


_forbid_installed_release()


@contextlib.contextmanager
def hidden_display(screen: str = "1400x900") -> Iterator[str]:
    """A private Xvfb display for the duration of the block.

    The process environment points at it too. On a Wayland desktop an inherited
    WAYLAND_DISPLAY makes GTK skip the X display, so the browser never opens it.
    """
    if not shutil.which("Xvfb"):
        raise SystemExit("Xvfb is required for this guard")
    # Xvfb picks a free display itself and names it on the pipe once it serves it. Picking the first
    # number without a socket and starting Xvfb there raced other jobs starting servers: the guard's
    # Xvfb lost the number and died, and the browser opened the winner's display (a 3840-wide screen
    # in a 3456x2160 guard).
    read_fd, write_fd = os.pipe()
    proc = subprocess.Popen(["Xvfb", "-displayfd", str(write_fd), "-screen", "0", f"{screen}x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(write_fd,))
    os.close(write_fd)
    with os.fdopen(read_fd) as pipe:
        number = pipe.readline().strip()
    if not number.isdigit() or proc.poll() is not None:
        proc.kill()
        raise SystemExit(f"Xvfb did not start a {screen} display")
    display = f":{number}"
    saved = dict(os.environ)
    os.environ.update(DISPLAY=display, MOZ_ENABLE_WAYLAND="0", GDK_BACKEND="x11")
    os.environ.pop("WAYLAND_DISPLAY", None)
    try:
        yield display
    finally:
        os.environ.clear()
        os.environ.update(saved)
        proc.terminate()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Marionette:
    """Minimal Marionette client: length-prefixed JSON over TCP, chrome context."""

    def __init__(self, port: int, timeout: float = 60):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=5)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.5)
        self.sock.settimeout(timeout)
        self._id = 0
        self._recv()  # server hello
        self.call("WebDriver:NewSession", {"capabilities": {}})
        self.call("Marionette:SetContext", {"value": "chrome"})

    def _recv(self):
        def recv(n):
            chunk = self.sock.recv(n)
            if not chunk:  # the browser is gone; recv would return b"" forever
                raise ConnectionError("Marionette closed the connection")
            return chunk

        buf = b""
        while b":" not in buf:
            buf += recv(1)
        size, rest = buf.split(b":", 1)
        while len(rest) < int(size):
            rest += recv(int(size) - len(rest))
        return json.loads(rest)

    def call(self, command: str, params: dict):
        self._id += 1
        data = json.dumps([0, self._id, command, params]).encode()
        self.sock.sendall(str(len(data)).encode() + b":" + data)
        while True:
            msg = self._recv()
            if isinstance(msg, list) and msg[1] == self._id:
                if msg[2]:
                    raise RuntimeError(f"{command}: {msg[2]}")
                return msg[3]

    def js(self, script: str):
        """Run chrome-context JS (in the browser window) and return its JSON value."""
        return self.call("WebDriver:ExecuteScript", {"script": script, "args": []}).get("value")

    def close(self):
        with contextlib.suppress(Exception):
            self.sock.close()


def marionette_args() -> List[str]:
    return ["--marionette"]


def marionette_env() -> Dict[str, str]:
    """This process's environment plus the chrome context Marionette needs:
    Firefox 159 grants it only through MOZ_REMOTE_ALLOW_SYSTEM_ACCESS, having
    dropped the --remote-allow-system-access flag. A launch given env= gets
    nothing else, so the display hidden_display() set is carried along."""
    return {**os.environ, "MOZ_REMOTE_ALLOW_SYSTEM_ACCESS": "1"}


def own_address() -> str:
    """This host's address on its default route. A UDP connect sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("198.51.100.1", 9))
        return probe.getsockname()[0]


STUN_COOKIE = 0x2112A442
# One of the servers that answer for the proxy's exit (zzzz-webrtc-exit-network.patch). Nobody asks it.
PUBLIC_STUN = "stun:stun.l.google.com:19302"


def stun_binding_response(request: bytes, ip: str, port: int) -> Optional[bytes]:
    """The answer to an RFC 8489 Binding request, mapping it to ip:port; None if it is not one."""
    if len(request) < 20:
        return None
    kind, _, cookie = struct.unpack("!HHI", request[:8])
    if kind != 0x0001 or cookie != STUN_COOKIE:
        return None
    attr = struct.pack("!HHBBHI", 0x0020, 8, 0, 1, port ^ (STUN_COOKIE >> 16),
                       int(ipaddress.IPv4Address(ip)) ^ STUN_COOKIE)
    return struct.pack("!HHI", 0x0101, len(attr), STUN_COOKIE) + request[8:20] + attr


class AnsweringStun:
    """A STUN server on this host that sees its clients at a public address, as
    one across a NAT does: a real server-reflexive candidate, with no network.
    Not on loopback: ICE pairs a host socket only with a server of its own kind."""

    MAPPED_IP = "198.51.100.20"

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((own_address(), 0))
        self.url = "stun:{}:{}".format(*self.sock.getsockname())
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                data, src = self.sock.recvfrom(2048)
            except OSError:
                return
            response = stun_binding_response(data, self.MAPPED_IP, src[1])
            if response:
                self.sock.sendto(response, src)

    def close(self) -> None:
        self.sock.close()


class Juggler:
    """Juggler on the browser's pipe: it reads fd 3 and writes fd 4, one JSON
    message per NUL-terminated frame. For what no Playwright release sends."""

    TIMEOUT = 60

    def __init__(self, binary: Path, profile: str):
        import fcntl  # not on Windows, where the other helpers run too

        browser_reads, self._write = os.pipe()
        self._read, browser_writes = os.pipe()
        # Above 4, so neither dup2 below closes the other's source.
        high = [fcntl.fcntl(fd, fcntl.F_DUPFD, 10) for fd in (browser_reads, browser_writes)]

        def wire():
            os.dup2(high[0], 3)
            os.dup2(high[1], 4)

        self.process = subprocess.Popen(
            [str(binary), "-no-remote", "-headless", "-profile", profile, "-juggler-pipe", "about:blank"],
            preexec_fn=wire, pass_fds=(3, 4), start_new_session=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for fd in (browser_reads, browser_writes, *high):
            os.close(fd)
        self._buffer = b""
        self._next_id = 0
        self.events = []

    def _message(self, deadline: float) -> dict:
        while b"\0" not in self._buffer:
            if not select.select([self._read], [], [], max(0, deadline - time.monotonic()))[0]:
                raise TimeoutError("the browser sent nothing in time")
            chunk = os.read(self._read, 65536)
            if not chunk:
                raise ConnectionError("the browser closed the pipe")
            self._buffer += chunk
        frame, self._buffer = self._buffer.split(b"\0", 1)
        return json.loads(frame)

    def call(self, method: str, params: dict, session: str = "") -> dict:
        self._next_id += 1
        message = {"id": self._next_id, "method": method, "params": params}
        if session:
            message["sessionId"] = session
        os.write(self._write, json.dumps(message).encode() + b"\0")
        deadline = time.monotonic() + self.TIMEOUT
        while True:
            reply = self._message(deadline)
            if reply.get("id") != self._next_id:
                self.events.append(reply)
                continue
            if "error" in reply:
                raise RuntimeError(f"{method}: {reply['error'].get('message', reply['error'])}")
            return reply.get("result", {})

    def event(self, method: str, match=lambda params: True, session: str = "") -> dict:
        deadline = time.monotonic() + self.TIMEOUT
        while True:
            for message in self.events:
                if (message.get("method") == method and message.get("sessionId", "") == session
                        and match(message.get("params", {}))):
                    self.events.remove(message)
                    return message
            self.events.append(self._message(deadline))

    def open_page(self, context: str, **options) -> Tuple[str, str, str]:
        """A new page of `context`: its target, its session and its main frame."""
        target = self.call("Browser.newPage", {"browserContextId": context, **options})["targetId"]
        attached = self.event("Browser.attachedToTarget", lambda p: p["targetInfo"]["targetId"] == target)
        session = attached["params"]["sessionId"]
        frame = self.event("Page.frameAttached", lambda p: "parentFrameId" not in p, session)
        return target, session, frame["params"]["frameId"]

    def close(self) -> None:
        # The whole group, so no content process outlives the guard.
        os.killpg(self.process.pid, signal.SIGKILL)
        self.process.wait()
        os.close(self._read)
        os.close(self._write)
