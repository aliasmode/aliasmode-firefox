r"""
A window a page opens gets the size and position its window.open() features
ask for, and every window reports its own content size; the window automation
opens reports the identity's position.

CamoufoxWindow.sys.mjs resizes a new browser window to the identity's outer
size and holds that size through startup. It did that to every window,
including one a page opened, so

    window.open('about:blank', '', 'width=400,height=300')

came back as large as the main window, where stock gives a 400x300 content area.
Only the windows automation opens are the identity's; a window with an opener
is sized as stock sizes it.

Position the same way: window.screenX/screenY answered the identity's
position for every window, so the popup below read the main window's
position instead of the left=37,top=41 it asked for. Now the first window is
moved to the identity's position and every window reports where it is.

innerWidth and innerHeight returned the identity's window.innerWidth and
innerHeight in every window, so that popup and every iframe reported the main
window's content size, larger than the popup's own outerWidth (#963). The
identity here carries both sizes, and a 300x150 iframe must report 300x150.

The popup's size is read several times across the startup hold, so a late
resize to the identity's size is caught too.

Every OS's identity is checked: the launcher used to draw one at random. The
identity's position places the real window, and a page reads that window as its
OS has it: a macOS identity off a Mac below the 25 px menu bar
(zz-window-menu-bar.patch), a Windows identity off Windows with the 8 px border
at its left. A page gives a popup's position as it reads it, so that one is the
requested one on every OS.

A popup has the address bar and the title bar of the system above its page, and
on Windows the border around it: outerWidth and outerHeight are larger than the
page by 16x80 there, 0x69 on macOS, and by the address bar's 41 px on Linux
without a window manager, as here. An identity of the system the browser runs
on has the real frame, which is none on the headless screen.

The real screen is larger than the claimed one here. A popup asked for beyond
its edge stops at the edge of the claimed screen's available area: it used to
stop at the real one's, so a page could read how large the real screen is.

A popup that is given neither size nor place is as large as its opener, and
stands 22 px beside it in Firefox on Windows and macOS. On Linux the window
manager put it anywhere on the real screen, beyond the claimed one too, also for
an identity of Linux itself.

Where it would cross the bottom of the available area, it stands at the top of it,
as in Firefox on Windows and macOS.

A popup without a place that is asked to be as large as possible fills the
claimed available area from the first moment on: read right after window.open()
it was as large as the real screen. A page can make its popup twice as large as
the available area, as stock allows, with one resize event: there were two, the
first with twice the size of the real screen. Stock Firefox 163.0b7 on a real
1920x1080 screen reads 1920x1080 at 0,0 and then 3840x2160 there.

After a click a page can open small windows too. Its own
(documentPictureInPicture) stands 100 and 180 px from the corner of the screen,
has the frame of a popup, at most 80 % of the screen's size, and opens again
where it was. A video's is at most a quarter as high as the available area. Both
took the real screen, which every profile of a computer shares.

Several videos open their window: each one damaged the memory of a headless
browser on Windows, which stopped after a few (headless-window-icon.patch).

    python browser/tests/playwright/patches/popup-window-size.py
"""

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

REQUESTED = [400, 300]
FRAME = [300, 150]
PLACED = [37, 41]
CLAIMED = [123, 45]
# A screen and window the claimed position fits in: the launcher clamps a
# position that would put the window off the screen.
CONFIG = {
    "window.screenX": CLAIMED[0],
    "window.screenY": CLAIMED[1],
    "screen.width": 1920,
    "screen.height": 1080,
    "window.innerWidth": 1366,
    "window.innerHeight": 643,
    "window.outerWidth": 1366,
    "window.outerHeight": 728,
}
# The available area of each OS, as baseline protection tells a page.
AVAILABLE = {"windows": (0, 1032), "macos": (25, 1004), "linux": (0, 1080)}
# The real screen, and what a popup of each OS has around its page.
REAL_SCREEN = {"MOZ_HEADLESS_WIDTH": "2560", "MOZ_HEADLESS_HEIGHT": "1440"}
AROUND = {"windows": [16, 80], "macos": [0, 69], "linux": [0, 41]}
# 80 % of the claimed screen.
LARGEST = [1536, 864]
PAGE = "https://camoufox.test/"
OWN_OS = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
READ = "() => [outerWidth, outerHeight, innerWidth, innerHeight, screenX, screenY]"
# A popup without a place: read at once and later, then made as large as possible,
# with the size at each resize event.
UNPLACED = """async (width, height, grow) => {
  const popup = open('', '', `width=${width},height=${height}`);
  const read = () => [popup.outerWidth, popup.outerHeight, popup.innerWidth, popup.innerHeight, popup.screenX, popup.screenY];
  const settled = async () => {
    let last, same = 0;
    while (same < 5) {
      await new Promise(resolve => setTimeout(resolve, 100));
      const now = String(read());
      same = now === last ? same + 1 : 0;
      last = now;
    }
    return read();
  };
  const result = {now: read(), later: await settled()};
  if (grow) {
    result.resizes = [];
    popup.addEventListener('resize', () => result.resizes.push([popup.outerWidth, popup.outerHeight]));
    const resized = new Promise(resolve => popup.addEventListener('resize', resolve, {once: true}));
    popup.resizeTo(9999, 9999);
    await resized;
    result.grown = await settled();
  }
  popup.close();
  return result;
}"""
# A page's own small window: it opens, or it takes another size, and is read once
# it has settled.
SMALL = """async ([action, values]) => {
  const open = action === 'open';
  const pip = open ? await documentPictureInPicture.requestWindow(...values) : documentPictureInPicture.window;
  if (!open) pip[action](...values);
  const read = () => [pip.outerWidth, pip.outerHeight, pip.innerWidth, pip.innerHeight, pip.screenX, pip.screenY];
  let last, same = 0;
  while (same < 5) {
    await new Promise(resolve => setTimeout(resolve, 100));
    const now = String(read());
    same = now === last ? same + 1 : 0;
    last = now;
  }
  return read();
}"""
HIGH_VIDEO = """async () => {
  const canvas = document.createElement('canvas');
  [canvas.width, canvas.height] = [300, 600];
  const context = canvas.getContext('2d');
  setInterval(() => { context.fillStyle = `rgb(${Date.now() % 255}, 0, 0)`; context.fillRect(0, 0, 300, 600); }, 40);
  const video = document.body.appendChild(document.createElement('video'));
  video.muted = true;
  video.srcObject = canvas.captureStream(25);
  await video.play();
  const small = await video.requestPictureInPicture();
  return [small.width, small.height];
}"""
FRAME_SIZE = f"""() => new Promise(resolve => {{
  const frame = document.createElement('iframe');
  frame.style = 'border:0;width:{FRAME[0]}px;height:{FRAME[1]}px';
  frame.onload = () => resolve([frame.contentWindow.innerWidth, frame.contentWindow.innerHeight]);
  document.body.appendChild(frame);
}})"""


async def unplaced(page, options):
    """Runs UNPLACED as the page itself: automation's own world cannot read a new popup."""
    await page.mouse.click(200, 200)  # A page opens a popup only after one.
    await page.add_script_tag(content=f"({UNPLACED})({options}).then(r => {{ document.body.dataset.read = JSON.stringify(r); }})")
    return json.loads(await page.evaluate("""async () => {
      const {dataset} = document.body;
      while (!dataset.read) await new Promise(resolve => setTimeout(resolve, 50));
      const {read} = dataset;
      delete dataset.read;
      return read;
    }"""))


async def probe(binary, os_name):
    from camoufox.async_api import AsyncCamoufox

    top, height = AVAILABLE[os_name]
    config = {**CONFIG, "screen.availLeft": 0, "screen.availTop": top,
              "screen.availWidth": 1920, "screen.availHeight": height}
    async with AsyncCamoufox(headless=True, os=os_name, executable_path=str(binary), config=config,
                             env={**os.environ, **REAL_SCREEN}, i_know_what_im_doing=True) as browser:
        page = await browser.new_page()
        await page.goto("about:blank")
        main_size = await page.evaluate("() => [innerWidth, innerHeight, outerWidth, outerHeight]")
        main_pos = await page.evaluate("() => [screenX, screenY]")
        frame_size = await page.evaluate(FRAME_SIZE)
        async with page.context.expect_page() as popup_info:
            await page.evaluate(
                f"() => {{ window.open('about:blank', '', "
                f"'width={REQUESTED[0]},height={REQUESTED[1]},"
                f"left={PLACED[0]},top={PLACED[1]}'); }}"
            )
        popup = await popup_info.value
        await popup.wait_for_load_state()
        readings, positions = [], []
        for _ in range(6):
            readings.append(await popup.evaluate("() => [innerWidth, innerHeight]"))
            positions.append(await popup.evaluate("() => [screenX, screenY]"))
            await asyncio.sleep(0.5)
        around = await popup.evaluate(READ)
        async with page.context.expect_page() as other_info:
            await page.evaluate("() => { window.open('about:blank', '', 'width=300,height=200,left=9999,top=9999'); }")
        other = await other_info.value
        await other.wait_for_load_state()
        await asyncio.sleep(1)
        corner = await other.evaluate(READ)
        async with page.context.expect_page() as free_info:
            await page.evaluate("() => { window.open('about:blank', '', 'popup'); }")
        free = await free_info.value
        await free.wait_for_load_state()
        await asyncio.sleep(1)
        beside = await free.evaluate(READ)

        await page.route(PAGE, lambda route: route.fulfill(content_type="text/html", body="<p>small windows</p>"))
        await page.goto(PAGE)
        huge = await unplaced(page, "9999, 9999, false")
        sized = await unplaced(page, "600, 700, true")
        high = await unplaced(page, "600, 930, false")
        await page.bring_to_front()
        small = {}
        for name, action, *values in (("first", "open"), ("smaller", "resizeTo", 360, 340), ("again", "open"),
                                      ("widened", "resizeBy", 9999, 9999), ("largest", "open", {"width": 3000, "height": 3000}),
                                      ("grown", "resizeTo", 9999, 9999)):
            await page.mouse.click(200, 200)  # Each needs a click of its own.
            small[name] = await page.evaluate(SMALL, [action, values])
        for _ in range(4):
            tab = await browser.new_page()
            await tab.mouse.click(200, 200)
            size = await tab.evaluate(HIGH_VIDEO)
            small.setdefault("video", size)  # Windows builds make a later one at least 136 wide.
            await tab.close()
        return main_size, main_pos, frame_size, readings, positions, around, corner, beside, huge, sized, high, small


def main() -> int:
    failures = []
    for os_name in ("windows", "macos", "linux"):
        main_size, main_pos, frame_size, readings, positions, around, corner, free, huge, sized, high, small = asyncio.run(
            probe(resolve_binary(), os_name))
        menu_bar = 25 if os_name == "macos" and sys.platform != "darwin" else 0
        border = 8 if os_name == "windows" and sys.platform != "win32" else 0
        claimed, placed = [CLAIMED[0] - border, CLAIMED[1] + menu_bar], PLACED
        print(f"{os_name}: main window inner and outer {main_size} at {main_pos}, iframe inner {frame_size}, "
              f"popup inner {readings} at {positions}; {around}, corner {corner}, free {free}, "
              f"huge {huge}, sized {sized}, high {high}, small {small}")
        if main_size[:2] != [CONFIG["window.innerWidth"], CONFIG["window.innerHeight"]]:
            failures.append(f"{os_name}: the main window's content area {main_size[:2]} is not the identity's")
        if main_size[2] == REQUESTED[0]:
            failures.append(f"{os_name}: the main window is the popup's width, so the check proves nothing")
        if frame_size != FRAME:
            failures.append(f"{os_name}: a {FRAME} iframe reports {frame_size}")
        if any(reading != REQUESTED for reading in readings):
            failures.append(f"{os_name}: the popup's content area is not the {REQUESTED} its features asked for")
        if main_pos != claimed:
            failures.append(f"{os_name}: the main window is not at the identity's position {claimed}")
        if any(position != placed for position in positions):
            failures.append(f"{os_name}: the popup does not report the position {placed} its features asked for")
        frame = AROUND["linux" if os_name == OWN_OS else os_name]
        if [around[0] - around[2], around[1] - around[3]] != frame:
            failures.append(f"{os_name}: the popup {around} is not {frame} larger than its page")
        top, height = AVAILABLE[os_name]
        if [corner[4] + corner[0], corner[5] + corner[1]] != [1920, top + height] or corner[2:4] != [300, 200]:
            failures.append(f"{os_name}: a 300x200 popup beyond the claimed screen's corner reads {corner}, "
                            f"not at the corner of its available area, 1920x{top + height}")
        # The own system's come from Firefox itself.
        if os_name != OWN_OS and free[:2] != main_size[2:]:
            failures.append(f"{os_name}: a popup without a size reads {free[:2]}, not its opener's {main_size[2:]}")
        beside = [main_pos[0] + 22, main_pos[1] + 22]
        # Firefox itself places those of the own system on Windows and macOS.
        placed_here = sys.platform == "linux" or os_name != OWN_OS
        if placed_here and free[4:] != beside:
            failures.append(f"{os_name}: a popup without a place reads {free[4:]}, not {beside}, 22 px beside its opener")
        full = [1920, height, 1920 - frame[0], height - frame[1], 0, top]
        for when in ("now", "later"):
            if huge[when] != full:
                failures.append(f"{os_name}: the largest popup reads {huge[when]} ({when}), not {full}, the claimed available area")
            if placed_here and sized[when] != [600 + frame[0], 700 + frame[1], 600, 700, *beside]:
                failures.append(f"{os_name}: a 600x700 popup without a place reads {sized[when]} ({when}), "
                                f"not that size with its frame at {beside}")
            crosses = beside[1] + 930 + frame[1] > top + height
            if placed_here and high[when][4:] != [beside[0], top if crosses else beside[1]]:
                failures.append(f"{os_name}: a 600x930 popup without a place reads {high[when]} ({when}), not "
                                f"{'at the top of the available area' if crosses else 'beside its opener'}")
        twice = [2 * 1920, 2 * height]
        if sized["resizes"] != [twice]:
            failures.append(f"{os_name}: a popup made as large as possible has the sizes {sized['resizes']} at its resize "
                            f"events, not once twice the available area, {twice}")
        if sized["grown"][:2] != twice or sized["grown"][4:] != sized["later"][4:]:
            failures.append(f"{os_name}: a popup made as large as possible reads {sized['grown']}, not {twice} at the place it had")
        place = [1920 - 400 - 100, 1080 - 300 - 180]
        inner = [360 - frame[0], 340 - frame[1]]
        for name, expected in {
            "first": [400 + frame[0], 300 + frame[1], 400, 300, *place],
            "smaller": [360, 340, *inner, *place],
            "again": [360, 340, *inner, *place],
        }.items():
            if small[name] != expected:
                failures.append(f"{os_name}: the {name} window of the page's own reads {small[name]}, not {expected}")
        if small["largest"][2:4] != LARGEST:
            failures.append(f"{os_name}: the largest window of the page's own shows {small['largest'][2:4]}, not {LARGEST}")
        for name in ("widened", "grown"):
            if small[name][:2] != LARGEST:
                failures.append(f"{os_name}: the {name} window of the page's own reads {small[name][:2]}, not {LARGEST}")
        if small["video"] != [round(height / 8), round(height / 4)]:
            failures.append(f"{os_name}: the window of a high video reads {small['video']}, not a quarter of {height}")
    for failure in failures:
        print(f"FAIL: {failure}")
    if failures:
        return 1
    print("PASS: a page's popup and small windows have the size, position and frame of its OS, and an iframe its own size")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
