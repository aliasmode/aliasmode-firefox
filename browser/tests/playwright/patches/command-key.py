"""
A shortcut has the command key of the OS the page is told.

macOS makes shortcuts with Command, every other OS with Control, and a page sees
the keys (zzz-identity-command-key.patch). Stock Firefox 159.0.1 on Windows 11,
Linux and macOS:
- the key is Control, ControlLeft, 17 or Meta, MetaLeft, 224;
- with Shift, the letter of a Control press is a capital, of a Command press not;
- Enter makes a keypress event with Control, none with Command;
- a key released while Command is held makes no keyup event;
- getModifierState('Accel') is that key, in the events a script makes too.

The guard presses the command key of this computer under each identity and reads
it as the page does. Firefox works with the real key, so the text is selected. In
a macOS identity it also presses Command itself, as a script for a Mac does. A
wheel event with Control is a pinch on every OS and stays. An event that a script
makes has the keys the script wrote, and a browser's event that a script
dispatches again has the keys it had.

    python browser/tests/playwright/patches/command-key.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import resolve_binary  # noqa: E402

PAGE = """<!doctype html><html><body><textarea id="field">some text</textarea>
<div id="box" style="width:200px;height:200px;background:#ccc"></div><script>
  const seen = [], read = (e) => [e.type, e.key || '', e.code || '', e.keyCode || 0,
    e.ctrlKey ? 'control' : e.metaKey ? 'meta' : '', e.getModifierState('Control'), e.getModifierState('Meta'),
    e.getModifierState('Accel')];
  let last;
  // On a slow computer the key is held long enough to repeat, as it does on Windows.
  for (const type of ['keydown', 'keypress', 'keyup', 'click', 'wheel'])
    addEventListener(type, (e) => { if (e.repeat) return; seen.push(read(e)); if (type === 'click') last = e; }, true);
  const again = () => { const before = read(last); dispatchEvent(last); return [before, seen.pop(), last.isTrusted]; };
  const own = (init) => read(new KeyboardEvent('x', init));
</script></body></html>"""
HOST = "Meta" if sys.platform == "darwin" else "Control"


def probe(binary, os_name):
    from camoufox.sync_api import Camoufox

    with Camoufox(executable_path=str(binary), headless=True, os=os_name, main_world_eval=True,
                  i_know_what_im_doing=True) as browser:
        page = browser.new_page()
        page.set_content(PAGE)
        page.click("#field")
        page.evaluate("mw:() => { seen.length = 0; }")
        page.keyboard.press(f"{HOST}+a")
        selected = page.evaluate("mw:() => field.selectionEnd - field.selectionStart")
        page.keyboard.press(f"{HOST}+Shift+Z")
        page.keyboard.press(f"{HOST}+Enter")
        page.click("#box", modifiers=[HOST])
        again = page.evaluate("mw:() => again()")
        page.keyboard.down("Control")
        page.mouse.wheel(0, 1)
        page.wait_for_timeout(300)
        page.keyboard.up("Control")
        if os_name == "macos":
            page.keyboard.press("Meta+Shift+Z")
        return {
            "seen": page.evaluate("mw:() => seen"),
            "again": again,
            "own": [page.evaluate("mw:(init) => own(init)", {f"{name}Key": True, "key": "Q"}) for name in ("ctrl", "meta")],
            "selected": selected,
        }


def main() -> int:
    failures = []
    for os_name in ("windows", "macos", "linux"):
        mac = os_name == "macos"
        name, code = ("Meta", 224) if mac else ("Control", 17)
        held = [name.lower(), not mac, mac, True]
        result = probe(resolve_binary(), os_name)
        seen = result["seen"]
        wheel = [event for event in seen if event[0] == "wheel"]
        # Without Shift's own events.
        keys = [event for event in seen if event[0].startswith("key") and event[1] != "Shift"]
        print(f"{os_name}: {seen}, again {result['again']}, own {result['own']}, selected {result['selected']}")

        def expect(what, got, wanted):
            if got != wanted:
                failures.append(f"{os_name}: {what} is {got}, not {wanted}")

        down = ["keydown", name, f"{name}Left", code, *held]
        up = ["keyup", name, f"{name}Left", code, "", False, False, False]

        def press(*key, keypress=False):
            types = ["keydown"] + (["keypress"] if keypress else []) + ([] if mac else ["keyup"])
            return [down, *([type, *key, *held] for type in types), up]

        wanted = [*press("a", "KeyA", 65), *press("z" if mac else "Z", "KeyZ", 90),
                  *press("Enter", "Enter", 13, keypress=not mac)]
        expect("a press", keys[: len(wanted)], wanted)
        if mac:
            expect("a press of Command", keys[-3:], press("z", "KeyZ", 90))
        click = ["click", "", "", 0, *held]
        expect("a click", [event for event in seen if event[0] == "click"], [click])
        expect("the click dispatched again", result["again"], [click, click, False])
        expect("a wheel event", wheel[:1], [["wheel", "", "", 0, "control", True, False, not mac]])
        expect("an event of a script", result["own"],
               [["x", "Q", "", 0, "control", True, False, not mac], ["x", "Q", "", 0, "meta", False, True, mac]])
        expect("the selected text", result["selected"], 9)
    for failure in failures:
        print("FAIL:", failure)
    print("failed" if failures else "passed")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
