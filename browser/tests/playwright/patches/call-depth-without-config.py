"""
The depth of a page's calls does not tell how long the launch's configuration is.

macOS keeps the environment of a process on top of its main thread's stack, from
where the JavaScript quota counts. The CAMOU_ variables took their length of it, so
each configuration had a call depth of its own (call-depth-without-config.patch).
Linux and Windows count from below the environment.

What PASS means: a page of a launch with 30,000 more bytes in its CAMOU_ variables
calls itself as deeply as one without them.

    python browser/tests/playwright/patches/call-depth-without-config.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

# The first rounds end earlier, before the optimising compiler has seen the function.
PROBE = """() => {
  const back = (i) => { try { return back(i + 1); } catch (e) { return i; } };
  let most = 0;
  for (let round = 0; round < 60; round++) most = Math.max(most, back(0));
  return most;
}"""

# 30,000 bytes are about 470 calls of the function.
SLACK = 40


def depth(**variables: str) -> int:
    from camoufox.sync_api import Camoufox

    with Camoufox(**launch_kwargs(env={**os.environ, **variables})) as browser:
        page = browser.new_page()
        page.goto("about:blank")
        return page.evaluate(PROBE)


def main() -> int:
    short, long = depth(), depth(CAMOU_UNUSED="x" * 30_000)
    ok = abs(short - long) <= SLACK
    print(f"  {'PASS' if ok else 'FAIL'} calls with a short configuration {short}, with a long one {long}")
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
