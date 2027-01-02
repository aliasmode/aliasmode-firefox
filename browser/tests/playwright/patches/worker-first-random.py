"""
A page whose worker is the first to need a random number goes on
(page-process-init.patch).

The random generator is a service that starts NSS, and a thread that is not the
main one starts NSS by a synchronous call to the main thread. The first page of
a process made a worker, the worker rounded a time (which takes a random
number), and the main thread asked for the same service before it took that
call: each waited for the other, and the page never answered again. Firefox
starts NSS in a process it prelaunches; AliasMode prelaunches none.

The page keeps its main thread busy while the worker asks, then asks itself.
Each context has a process of its own, and nothing is painted, because a first
paint takes a random number as well.

    python browser/tests/playwright/patches/worker-first-random.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import launch_kwargs  # noqa: E402

PAGE = """<script>
const worker = new Worker(URL.createObjectURL(new Blob([`
  postMessage("started");
  onmessage = () => postMessage(new File([], "f").lastModified > 0);`])));
worker.onmessage = () => {
  worker.onmessage = e => { document.title = [read, e.data]; };
  worker.postMessage("ask");
  let sum = 0;
  for (let i = 0; i < 3e8; i++) sum ^= i;
  const read = Date.now() > 0;
};
</script>"""


def main() -> int:
    from camoufox.sync_api import Camoufox
    from playwright.sync_api import TimeoutError as PageStopped

    with Camoufox(**launch_kwargs(humanize=False, i_know_what_im_doing=True)) as browser:
        for turn in range(3):
            page = browser.new_context().new_page()
            page.set_content(PAGE)
            try:
                page.wait_for_function("() => document.title === 'true,true'", timeout=30_000)
            except PageStopped:
                print(f"FAIL: page {turn + 1} and its worker wait for each other.")
                return 1
    print("PASS: a page and its worker both get their first random number.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
