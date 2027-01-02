r"""
Verify the computer never starts the program again without its profile.

The launcher gives a profile its configuration, its proxy and its folder. A
start by the computer has none of them: what opens is an empty profile on the
person's own network, in a window that looks like the one of the profile.

  Start menu       no "AliasMode Private Browsing", which Firefox makes for a
                   new profile
  taskbar          on Windows the menu of the button lists no pages and tasks,
                   the window is not there for pinning and relaunching, and a
                   site cannot be added to the taskbar
  sign-in          the settings do not offer to open the program with the
                   computer, and Windows is not asked to start it again after
                   an update
  notification     on Windows a click on one of a closed profile does not
                   start the program
  session manager  on Linux the program does not register with one, which
                   would start it again after the next sign-in

camoufox.cfg turns most of these off, zz-no-bare-relaunch.patch does the
pinning and the session manager. On macOS the patch also calls
disableRelaunchOnLogin and offers no page to Handoff, which would open it on
the person's other devices. Neither can be read back.

    python browser/tests/playwright/patches/no-bare-relaunch.py
"""

import contextlib
import ctypes
import socket
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import Marionette, free_port, launch_kwargs, marionette_args, marionette_env, resolve_binary  # noqa: E402

WINDOWS = sys.platform == "win32"
# Firefox's own function writes the entry and notes that in a pref. On Linux it fails instead, for want of a Start menu.
START_MENU = """
const { StartupOSIntegration } = ChromeUtils.importESModule("moz-src:///browser/components/shell/StartupOSIntegration.sys.mjs");
return StartupOSIntegration.ensurePrivateBrowsingShortcutExists().then(
  () => Services.prefs.getBoolPref("browser.privacySegmentation.createdShortcut", false), String);
"""
LAUNCH_ON_LOGIN = 'return Services.prefs.getBoolPref("browser.startup.windowsLaunchOnLogin.enabled", false)'
# The key tells the notification server of Firefox to start nothing.
NOTIFICATION = """
const alert = Cc["@mozilla.org/windows-alert-notification;1"].createInstance(Ci.nsIWindowsAlertNotification);
alert.init("name", "", "title", "text", true);
return Cc["@mozilla.org/system-alerts-service;1"].getService(Ci.nsIWindowsAlertsService)
  .getXmlStringForWindowsAlert(alert).includes("skipNotificationServer");
"""
TASKBAR = """
const { WinTaskbarJumpList } = ChromeUtils.importESModule("resource:///modules/WindowsJumpLists.sys.mjs");
const { TaskbarTabsUtils } = ChromeUtils.importESModule("moz-src:///browser/components/taskbartabs/TaskbarTabsUtils.sys.mjs");
const window = Services.wm.getMostRecentWindow("navigator:browser");
return [WinTaskbarJumpList._enabled, TaskbarTabsUtils.isEnabled(), Services.appinfo.processID,
        window.docShell.treeOwner.QueryInterface(Ci.nsIInterfaceRequestor).getInterface(Ci.nsIBaseWindow).nativeHandle];
"""
APP_USER_MODEL = "9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"
PREVENT_PINNING = 9


@contextlib.contextmanager
def session_manager():
    """An address for SESSION_MANAGER, and the list of the programs that came to it."""
    came = []
    if sys.platform != "linux":
        yield {}, came
        return
    with tempfile.TemporaryDirectory(prefix="session-") as folder, socket.socket(socket.AF_UNIX) as server:
        server.bind(f"{folder}/manager")
        server.listen()

        def serve():
            with contextlib.suppress(OSError):
                while True:
                    client, _ = server.accept()
                    came.append(1)
                    client.close()

        threading.Thread(target=serve, daemon=True).start()
        yield {"SESSION_MANAGER": f"unix/{socket.gethostname()}:{folder}/manager"}, came


def prevents_pinning(window: int) -> bool:
    """System.AppUserModel.PreventPinning of the window."""
    from ctypes import wintypes

    def guid(text: str):
        value = (ctypes.c_byte * 16)()
        ctypes.oledll.ole32.CLSIDFromString("{%s}" % text, ctypes.byref(value))
        return value

    class Key(ctypes.Structure):
        _fields_ = [("format", ctypes.c_byte * 16), ("id", wintypes.DWORD)]

    class Variant(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ushort), ("reserved", ctypes.c_ushort * 3), ("value", ctypes.c_short),
                    ("rest", ctypes.c_byte * 14)]

    store = ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))()
    ctypes.oledll.shell32.SHGetPropertyStoreForWindow(
        wintypes.HWND(window), ctypes.byref(guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")), ctypes.byref(store))
    value = Variant()
    get_value = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(store.contents[5])
    get_value(store, ctypes.byref(Key(guid(APP_USER_MODEL), PREVENT_PINNING)), ctypes.byref(value))
    return bool(value.value)


def starts_after_update(pid: int) -> bool:
    kernel = ctypes.windll.kernel32
    process = kernel.OpenProcess(0x0410, False, pid)  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
    size = ctypes.c_ulong()
    try:
        return kernel.GetApplicationRestartSettings(process, None, ctypes.byref(size), None) == 0
    finally:
        kernel.CloseHandle(process)


def main() -> int:
    from camoufox.sync_api import Camoufox
    from playwright.sync_api import sync_playwright

    problems = []
    port = free_port()
    with session_manager() as (env, came):
        # Without canvas_noise the launcher may start the bare program first, to read the host's GPU.
        with Camoufox(**launch_kwargs(headless=not WINDOWS, args=marionette_args(), env={**marionette_env(), **env},
                                      canvas_noise=True, i_know_what_im_doing=True,
                                      firefox_user_prefs={"marionette.port": port})) as browser:
            browser.new_page()
            marionette = Marionette(port)
            try:
                made = marionette.js(START_MENU)
                if made is not False:
                    problems.append(f"a new profile gets an entry in the Start menu ({made})")
                if marionette.js(LAUNCH_ON_LOGIN):
                    problems.append("the settings offer to open the program when the computer starts")
                if WINDOWS:
                    if not marionette.js(NOTIFICATION):
                        problems.append("a click on a notification of a closed profile starts the program")
                    listed, sites, pid, window = marionette.js(TASKBAR)
                    if listed:
                        problems.append("the menu of the taskbar button lists pages and tasks")
                    if sites:
                        problems.append("a site can be added to the taskbar")
                    if not prevents_pinning(int(window, 16)):
                        problems.append("the window can be pinned and relaunched from the taskbar")
                    if starts_after_update(pid):
                        problems.append("Windows starts the program again after a restart of the computer")
            finally:
                marionette.close()
        if came:
            problems.append("the program registers with the session manager")
        elif env:
            with sync_playwright() as p:
                p.firefox.launch(executable_path=str(resolve_binary()), env={**marionette_env(), **env}).close()
            if not came:
                problems.append("without a configuration it did not register with the session manager either: is libSM here?")
    for problem in problems:
        print(f"FAIL: {problem}")
    if not problems:
        print("PASS: the computer has no way to start the program without its profile.")
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
