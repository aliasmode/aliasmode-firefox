/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// Camoufox's per-window and startup work. It lives here rather than in
// browser-init.js because chrome://browser/content/ is content-accessible: a page
// can load that file and read its functions back, so it must stay byte-identical
// to stock. Registered by category entries in camoufox-window-module.patch.

import { AppConstants } from "resource://gre/modules/AppConstants.sys.mjs";

const HTML_NS = "http://www.w3.org/1999/xhtml";

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  AddonManager: "resource://gre/modules/AddonManager.sys.mjs",
  FileUtils: "resource://gre/modules/FileUtils.sys.mjs",
});

// Default-branch prefs are never written to prefs.js, so they reset every launch.
const ADDONS_INSTALLED_PREF = "camoufox.addons.installed";
const CERTS_IMPORTED_PREF = "camoufox.certificates.imported";
const WINDOW_PLACED_PREF = "camoufox.window.placed";

function debug(msg) {
  ChromeUtils.camouDebug(msg);
}

function onceThisLaunch(pref) {
  const defaults = Services.prefs.getDefaultBranch("");
  if (defaults.getBoolPref(pref, false)) {
    return false;
  }
  defaults.setBoolPref(pref, true);
  return true;
}

function processRawCertificate(content) {
  return content.replace(/\-{5}[\w]+\s[\w]+\-{5}/g, "").replace(/\s/g, "");
}

function importCertificate(certdb, certData, source) {
  try {
    certdb.addCertFromBase64(certData, "C,C,C", "");
    debug("Successfully imported " + source + " certificate");
  } catch (e) {
    debug("Failed to import " + source + " certificate: " + e);
  }
}

async function readCertFile(path) {
  debug("Reading certificate file: " + path);
  const file = new lazy.FileUtils.File(path);
  const ioService = Cc["@mozilla.org/network/io-service;1"].getService(Ci.nsIIOService);
  const channel = ioService.newChannelFromURI(
    ioService.newFileURI(file),
    null,
    Services.scriptSecurityManager.getSystemPrincipal(),
    null,
    Ci.nsILoadInfo.SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL,
    Ci.nsIContentPolicy.TYPE_OTHER
  );
  const inputStream = Cc["@mozilla.org/scriptableinputstream;1"].createInstance(
    Ci.nsIScriptableInputStream
  );
  const input = channel.open();
  inputStream.init(input);
  const content = inputStream.read(input.available());
  inputStream.close();
  input.close();
  return processRawCertificate(content);
}

async function installTemporaryAddon(addonPath) {
  const addon = await lazy.AddonManager.installTemporaryAddon(new lazy.FileUtils.File(addonPath));
  Services.obs.notifyObservers(null, "devtools-installed-addon", addon.id);
  return addon;
}

function installAddons() {
  const addonPaths = ChromeUtils.camouGetStringList("addons");
  if (!addonPaths?.length || !onceThisLaunch(ADDONS_INSTALLED_PREF)) {
    return;
  }
  Promise.all(addonPaths.map(installTemporaryAddon))
    .then(addons => debug("Installed " + addons.length + " addon(s)"))
    .catch(e => debug("Failed to install addons: " + e));
}

function importCertificates() {
  const certsPaths = ChromeUtils.camouGetStringList("certificatePaths");
  const certsRaw = ChromeUtils.camouGetStringList("certificates");
  if (!(certsPaths?.length || certsRaw?.length) || !onceThisLaunch(CERTS_IMPORTED_PREF)) {
    return;
  }
  debug("Found certificates to import");
  let certdb = Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB);
  try {
    certdb = Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB2);
  } catch (e) {}
  if (certsPaths?.length) {
    debug("Processing " + certsPaths.length + " certificate files");
    Promise.all(certsPaths.map(readCertFile))
      .then(all => all.forEach(certData => importCertificate(certdb, certData, "from file")))
      .catch(e => debug("Failed to read certificate files: " + e));
  }
  for (const rawCert of certsRaw || []) {
    try {
      importCertificate(certdb, processRawCertificate(rawCert), "raw");
    } catch (e) {
      debug("Failed to process raw certificate: " + e);
    }
  }
}

function applyWindowPosition(win) {
  // screenX/screenY are not spoofed: the first window is moved to the
  // identity's position, so it reports it, and a popup or a moved window
  // reports where it really is, as in stock. 0 is a position, so an absent
  // key reads as a value no screen has (the WebIDL argument cannot be NaN).
  const UNSET = -1e9;
  const x = ChromeUtils.camouGetDouble("window.screenX", UNSET);
  const y = ChromeUtils.camouGetDouble("window.screenY", UNSET);
  if (x === UNSET && y === UNSET) {
    return;
  }
  // The system places every later window, as in stock. The identity's position
  // would put it exactly over the first one.
  if (!onceThisLaunch(WINDOW_PLACED_PREF)) {
    return;
  }
  // The window manager places a window when it maps it, after load, so the
  // position is held until a second after the first paint. A move after that
  // is the user's. It is only ever made to a normal window: moving a
  // fullscreen or maximized one restores it.
  let deadline = Infinity;
  const place = event => {
    if (event) {
      deadline = Math.min(deadline, Date.now() + 1000);
    }
    if (Date.now() > deadline) {
      win.removeEventListener("MozAfterPaint", place);
      return;
    }
    if (win.windowState !== win.STATE_NORMAL) {
      return;
    }
    const tx = x === UNSET ? win.screenX : x;
    const ty = y === UNSET ? win.screenY : y;
    if (win.screenX !== tx || win.screenY !== ty) {
      win.moveTo(tx, ty);
    }
  };
  place();
  win.addEventListener("MozAfterPaint", place);
}

// The system the identity claims, as Services.appinfo.OS names it.
function claimedSystem() {
  const platform = ChromeUtils.camouGetString("navigator.platform");
  if (!platform) {
    return Services.appinfo.OS;
  }
  return platform.startsWith("Win") ? "WINNT" : platform.startsWith("Mac") ? "Darwin" : "Linux";
}

// The available area of the screen the identity claims, as a page reads it.
// Outside fullscreen a real window is never larger than the available area of
// its screen. Stock's baseline fingerprinting protection derives that area from
// the screen size: less 48px on Windows and 76px on macOS.
function claimedAvailSize() {
  const width = ChromeUtils.camouGetInt("screen.width");
  const height = ChromeUtils.camouGetInt("screen.height");
  if (!width || !height) {
    return null;
  }
  return { width, height: height - { WINNT: 48, Darwin: 76, Linux: 0 }[claimedSystem()] };
}

// What nobody sees of a window's frame, in CSS pixels: the border on Windows, and
// on Linux the shadow, where Firefox draws the title bar itself. A page of an
// identity of another system reads that system's frame instead
// (nsGlobalWindowOuter::ClaimedFrame), so the real window is larger by it. 0 for
// every other identity.
function hiddenFrame(win) {
  const root = win.document.documentElement;
  if (claimedSystem() === Services.appinfo.OS || !root.hasAttribute("customtitlebar")) {
    return { left: 0, top: 0, width: 0, height: 0 };
  }
  // Chrome reads the identity's innerWidth/innerHeight too, so the window is measured.
  const client = root.getBoundingClientRect();
  return {
    left: Math.round(win.mozInnerScreenX - win.screenX),
    top: Math.round(win.mozInnerScreenY - win.screenY),
    width: Math.round(win.outerWidth - client.width),
    height: Math.round(win.outerHeight - client.height),
  };
}

// How much larger than the claimed available area the window may be. A page reads
// a pop-up with the title bar of the claimed system, and that fits there as well.
function overhang(win) {
  if (win.toolbar.visible) {
    return hiddenFrame(win);
  }
  const [width, height] = ChromeUtils.camouMissingFrame(win).map(side => side / win.devicePixelRatio);
  return { width: -width, height: -height };
}

// Whether the content has the size that its page last asked for
// (BrowserParent::RecvSetDimensions).
function hasPageSize(win) {
  const asked = win.gBrowser.selectedBrowser.getAttribute("pagesize")?.split("x");
  const client = win.document.documentElement.getBoundingClientRect();
  return !!asked && Math.abs(asked[0] - client.width) <= 2 && Math.abs(asked[1] - client.height) <= 2;
}

// Moves a new pop-up inside the claimed available area, as the window manager
// does on a screen of that size once the window has its frame.
function moveInsideClaimedScreen(win) {
  const avail = claimedAvailSize();
  if (!avail || claimedSystem() !== Services.appinfo.OS || Services.appinfo.isWayland ||
      win.windowState !== win.STATE_NORMAL || onClaimedScreen(win)) {
    return;
  }
  const real = realScreenRect(win, true);
  // A headless Mac has no menu bar, but a page is told of one (stock's 25px), and
  // no window stands above it.
  const top = Math.max(real.y, realScreenRect(win, false).y + (claimedSystem() === "Darwin" ? 25 : 0));
  const x = Math.max(real.x, Math.min(win.screenX, real.x + avail.width - win.outerWidth));
  const y = Math.max(top, Math.min(win.screenY, top + avail.height - win.outerHeight));
  if (x !== win.screenX || y !== win.screenY) {
    win.moveTo(x, y);
  }
}

// The real screen the window is on, or its available area, in the window's CSS
// pixels. window.screen reports the claimed screen, also to chrome code.
function realScreenRect(win, availableOnly) {
  const screen = Cc["@mozilla.org/gfx/screenmanager;1"]
    .getService(Ci.nsIScreenManager)
    .screenForRect(win.screenX, win.screenY, win.outerWidth, win.outerHeight);
  const [x, y, width, height] = [{}, {}, {}, {}];
  if (availableOnly) {
    screen.GetAvailRectDisplayPix(x, y, width, height);
  } else {
    screen.GetRectDisplayPix(x, y, width, height);
  }
  // Desktop pixels are device pixels on Windows, so on a scaled display they
  // are more than the CSS pixels a window is sized in.
  const scale = screen.contentsScaleFactor / screen.defaultCSSScaleFactor;
  return {
    x: Math.round(x.value * scale),
    y: Math.round(y.value * scale),
    width: Math.floor(width.value * scale),
    height: Math.floor(height.value * scale),
  };
}

// Whether the window is where stock would show it: on the system the identity
// claims, on a screen no larger than the claimed one. Stock derives the
// available area from the screen size alone, so its own window is larger than
// that area too when it is maximized and the taskbar or the Dock is small or
// hidden, and when it is snapped to a side of the screen.
function onClaimedScreen(win) {
  if (claimedSystem() !== Services.appinfo.OS) {
    return false;
  }
  const real = realScreenRect(win, false);
  return real.width <= ChromeUtils.camouGetInt("screen.width") &&
         real.height <= ChromeUtils.camouGetInt("screen.height");
}

// Keeps the window inside the claimed screen once the startup hold in
// applyWindowSize is over (holding() turns false): a resize past the claimed
// available area is undone, and a maximize on a real screen larger than the
// claimed one gives the claimed available area instead. Fullscreen covers the
// real screen and is left alone, so video keeps playing, and so is every window
// that is where stock would show it (onClaimedScreen).
function keepInsideClaimedScreen(win, holding = () => false) {
  const avail = claimedAvailSize();
  if (!avail) {
    return;
  }
  // The size a maximize gave on a screen larger than the claimed one, and the
  // window before it.
  let maximized = null;
  // A size the window manager refuses is not asked for again.
  let refused = "";
  let busy = false;
  const bounds = () => ({ x: win.screenX, y: win.screenY, width: win.outerWidth, height: win.outerHeight });
  const place = b => {
    // Wayland tells no window its place: one put back "at 0,0" would lose the
    // place a page reads (nsIWidget::GetAskedPlace).
    if (!Services.appinfo.isWayland) {
      win.moveTo(b.x, b.y);
    }
    win.resizeTo(b.width, b.height);
  };
  const sameSize = (a, b) => Math.abs(a.width - b.width) <= 2 && Math.abs(a.height - b.height) <= 2;
  // The window as it was before the maximize. On Linux the window manager puts it
  // back later, and until then a move is refused; read at once, the window from
  // before was the maximized one.
  const restored = async () => {
    const maximizedBounds = bounds();
    win.restore();
    const deadline = Date.now() + 1000;
    let now = bounds();
    let settled = win.windowState === win.STATE_NORMAL;
    while (!settled && Date.now() < deadline) {
      await new Promise(resolve => win.setTimeout(resolve, 16));
      if (win.closed) {
        return null;
      }
      const last = now;
      now = bounds();
      settled = win.windowState === win.STATE_NORMAL && !sameSize(now, maximizedBounds) && sameSize(now, last);
    }
    return win.windowState === win.STATE_NORMAL ? now : null;
  };
  const fitMaximized = async () => {
    const real = realScreenRect(win, true);
    // On a screen no larger than the claimed one the window stays maximized.
    if (real.width <= avail.width && real.height <= avail.height) {
      return;
    }
    // On a larger screen it gets what a maximize gives on the claimed screen,
    // its whole available area, here at the corner of the real one. Maximizing
    // that window again puts back the window from before, as a restore does.
    const before = await restored();
    if (!before) {
      return;
    }
    if (maximized && sameSize(before, maximized)) {
      place(maximized.before);
      maximized = null;
      return;
    }
    const hidden = hiddenFrame(win);
    maximized = {
      width: Math.min(real.width, avail.width) + hidden.width,
      height: Math.min(real.height, avail.height) + hidden.height,
      before,
    };
    place({ ...maximized, x: real.x - hidden.left, y: real.y - hidden.top });
  };
  const fitNormal = () => {
    if (holding()) {
      return;
    }
    // A resize past the claimed screen is undone, but not one by the page: its
    // window can be twice as large as the available area, as in stock.
    if (hasPageSize(win)) {
      return;
    }
    const hidden = overhang(win);
    const width = Math.min(win.outerWidth, avail.width + hidden.width);
    const height = Math.min(win.outerHeight, avail.height + hidden.height);
    if (width === win.outerWidth && height === win.outerHeight) {
      refused = "";
      return;
    }
    if (refused === `${width}x${height}`) {
      return;
    }
    refused = `${width}x${height}`;
    win.resizeTo(width, height);
  };
  // Events it causes itself while it runs are ignored.
  const run = async (state, step) => {
    if (busy || win.closed || win.fullScreen || win.windowState !== state || onClaimedScreen(win)) {
      return;
    }
    busy = true;
    try {
      await step();
    } finally {
      busy = false;
    }
  };
  let maximizePending = false;
  let fullscreen = false;
  const fit = () => {
    // The first event after fullscreen comes before the system puts back the
    // size from before, and an answer to it would replace that size.
    const left = fullscreen && !win.fullScreen;
    fullscreen = win.fullScreen;
    if (left) {
      return;
    }
    if (win.windowState !== win.STATE_MAXIMIZED) {
      run(win.STATE_NORMAL, fitNormal);
      return;
    }
    // Answered once the maximize is done: a window restored from inside it
    // on Windows stays where the maximize put it, with its title bar off screen.
    if (!maximizePending) {
      maximizePending = true;
      Services.tm.dispatchToMainThread(() => {
        maximizePending = false;
        run(win.STATE_MAXIMIZED, fitMaximized);
      });
    }
  };
  win.addEventListener("resize", fit);
  win.addEventListener("sizemodechange", fit);
  fit();
}

function applyWindowSize(win) {
  // The real window is resized to the identity's size; pinning the document
  // instead deadlocks Juggler's viewport handshake (daijro/camoufox#666).
  // Without an identity size, stock's own startup sizing applies. So it does
  // for a window that a page or an add-on (a popup: it has no toolbar) opened:
  // stock gives it the size that was asked for.
  const appWindow = win.docShell.treeOwner
    .QueryInterface(Ci.nsIInterfaceRequestor)
    .getInterface(Ci.nsIAppWindow);
  if (appWindow.initialOpenWindowInfo || !win.toolbar.visible) {
    // Where GTK draws the frame, the window reads as larger by it until its
    // first paint, and a high popup would be made smaller for nothing.
    win.addEventListener("MozAfterPaint", () => {
      moveInsideClaimedScreen(win);
      keepInsideClaimedScreen(win);
    }, { once: true });
    return;
  }
  applyWindowPosition(win);
  // AliasMode: the identity's size is the first size only, and never more
  // than its screen.
  const avail = claimedAvailSize();
  const hidden = hiddenFrame(win);
  const outerWidth = Math.min(ChromeUtils.camouGetInt("window.outerWidth"), (avail?.width ?? Infinity) + hidden.width);
  const outerHeight = Math.min(ChromeUtils.camouGetInt("window.outerHeight"), (avail?.height ?? Infinity) + hidden.height);
  const innerWidth = ChromeUtils.camouGetInt("window.innerWidth");
  const innerHeight = ChromeUtils.camouGetInt("window.innerHeight");
  if (!(outerWidth || outerHeight || innerWidth || innerHeight)) {
    keepInsideClaimedScreen(win);
    return;
  }
  const doc = win.document;
  const stack = win.gBrowser.selectedBrowser.closest(".browserStack");
  // An inner size is met by sizing the content area, so the window manager
  // adds its frame to it as it does for stock, and outerWidth/outerHeight and
  // the window's placement follow. Sizing to the outer size instead runs before
  // the frame exists, so the frame lands on top of it. Chrome reads the
  // identity's innerWidth/innerHeight too, so the window is measured: the
  // content area starts where the toolbars end and runs to the window's edge.
  // The bookmarks toolbar shown only on a new tab takes its own room from the
  // content area, as in stock; it is not part of the identity's outer chrome.
  const newTabToolbar = () => {
    const bar = doc.getElementById("PersonalToolbar");
    if (!bar || bar.collapsed ||
        Services.prefs.getCharPref("browser.toolbars.bookmarks.visibility", "newtab") !== "newtab") {
      return 0;
    }
    return bar.getBoundingClientRect().height;
  };
  const misfit = () => {
    const client = doc.documentElement.getBoundingClientRect();
    const start = stack.getBoundingClientRect();
    return [
      innerWidth
        ? Math.round(innerWidth + start.left - client.width)
        : outerWidth ? outerWidth - win.outerWidth : 0,
      innerHeight
        ? Math.round(innerHeight + start.top - newTabToolbar() - client.height)
        : outerHeight ? outerHeight - win.outerHeight : 0,
    ];
  };
  // Hold that size through startup: mutter auto-maximizes a new window
  // covering >= 80% of the work area. After the deadline a change is the user's.
  // Where the window cannot grow to the identity's viewport, the content is
  // pinned to that size and still lays out at it. The pin comes off once the
  // real content area is the identity's: from then on the content area
  // follows the window, as in stock (fullscreen, the find bar).
  let pin = null;
  const unpin = () => {
    if (pin && !misfit().some(Boolean)) {
      pin.remove();
      pin = null;
      doc.getElementById("browser")?.style.removeProperty("box-sizing");
    }
  };
  if (innerWidth || innerHeight) {
    doc.getElementById("browser")?.style.setProperty("box-sizing", "content-box");
    pin = doc.createElement("style");
    pin.textContent = `
    .browserStack {
      ${innerWidth ? `width: ${innerWidth}px !important;` : ""}
      ${innerHeight ? `height: ${innerHeight}px !important;` : ""}
      ${innerHeight ? "flex: unset !important;" : ""}
      overflow: auto;
      contain: size;
      scrollbar-width: none;
    }
  `;
    doc.head.appendChild(pin);
  }

  // Only the window manager's changes are undone: a page entering fullscreen
  // or the find bar taking room from the content area leaves the outer size
  // or the size mode to the page and the user, as in stock.
  // An X11 window manager's frame (_NET_FRAME_EXTENTS) can arrive after the
  // window maps. It changes only the margins Firefox adds to the outer size,
  // and with the content area unchanged no resize event fires, so the hold
  // also checks on a timer.
  const deadline = Date.now() + 5000;
  let held = null;
  let holdTimer = null;
  let holding = true;
  const stopHolding = () => {
    holding = false;
    win.removeEventListener("sizemodechange", holdStartupSize);
    win.removeEventListener("resize", holdStartupSize);
    win.clearInterval(holdTimer);
  };
  const holdStartupSize = () => {
    // AliasMode: a maximize, the user's or the window manager's, ends the
    // hold instead of being undone; keepInsideClaimedScreen answers it.
    if (Date.now() > deadline || win.windowState === win.STATE_FULLSCREEN ||
        win.windowState === win.STATE_MAXIMIZED) {
      stopHolding();
      return;
    }
    if (held && held[0] === win.outerWidth && held[1] === win.outerHeight &&
               !misfit().some(Boolean)) {
      // The window being at the held size is not enough: the toolbars can
      // reflow after it got there (84px to 72px tall, a few hundred ms in, on
      // a loaded host) with no resize event, which left the content area
      // 12px too tall for the rest of the launch.
      unpin();
      return;
    }
    const [dw, dh] = misfit();
    if (dw || dh) {
      win.resizeBy(dw, dh);
    } else {
      unpin();
    }
    held = [win.outerWidth + dw, win.outerHeight + dh];
  };
  holdStartupSize();
  win.addEventListener("sizemodechange", holdStartupSize);
  win.addEventListener("resize", holdStartupSize);
  holdTimer = win.setInterval(holdStartupSize, 100);
  keepInsideClaimedScreen(win, () => holding && Date.now() <= deadline);
  // A driver's viewport takes over from the identity's startup size at once.
  win.addEventListener(
    "CamoufoxViewportSized",
    () => {
      stopHolding();
      if (pin) {
        pin.remove();
        pin = null;
        doc.getElementById("browser")?.style.removeProperty("box-sizing");
      }
    },
    { once: true }
  );
}

function applyWindowLabel(win) {
  // The label leads the OS window title (taskbar, window switcher) and shows
  // in a pill next to the address bar, so a user can tell profiles apart.
  // Only browser chrome changes: a page's document.title is untouched, and the
  // pill is shorter than the toolbar's buttons, so the toolbar and the content
  // area below it keep their size.
  const label = ChromeUtils.camouGetString("aliasmode:windowLabel");
  if (!label) {
    return;
  }
  const gBrowser = win.gBrowser;
  const stockTitle = gBrowser.getWindowTitleForBrowser;
  gBrowser.getWindowTitleForBrowser = function (browser) {
    return label + " — " + stockTitle.call(this, browser);
  };
  gBrowser.updateTitlebar();

  const pill = win.document.createXULElement("label");
  pill.id = "aliasmode-profile-label";
  pill.textContent = label;
  pill.setAttribute("tooltiptext", label);
  // Hidden in popups with the toolbar's other extras; toolbar customization
  // and overflow leave it where it is.
  pill.className = "chromeclass-toolbar-additional";
  pill.setAttribute("skipintoolbarset", "true");
  pill.setAttribute("overflows", "false");
  pill.style.cssText = `
    align-self: center; flex: 0 1 auto; min-width: 0; max-width: 240px;
    box-sizing: border-box; max-height: 24px; margin: 0 4px; padding: 4px 10px;
    border-radius: 8px; line-height: 16px; white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; color: inherit;
    background-color: color-mix(in srgb, var(--color-accent-primary, AccentColor) 18%, transparent);
  `;
  win.document.getElementById("urlbar-container")?.after(pill);
}

// The profile's number on the window's icon (Windows, Linux) or the Dock icon
// (macOS), so the icons of different profiles' windows differ. On Windows each
// profile has its own taskbar button (taskbar.grouping.useprofile in
// camoufox.cfg), which shows the window's icon. None of it reaches a page.
function applyWindowBadge(win) {
  const badge = ChromeUtils.camouGetString("aliasmode:windowBadge");
  if (!badge || Services.env.get("MOZ_HEADLESS")) {
    return;
  }
  const failed = e => debug(`CamoufoxWindow applyWindowBadge failed: ${e}`);
  if (AppConstants.platform == "macosx") {
    // The process has one Dock icon. mac-dock-badge-size.patch lays a badge
    // image this large over the whole of it.
    dockBadge ??= decodedImage(badgeCanvas(win, 512, ctx => drawBadge(ctx, 512, badge, 0.52, 0.04)))
      .then(image => Cc["@mozilla.org/widget/macdocksupport;1"].getService(Ci.nsIMacDockSupport).setBadgeImage(image))
      .catch(failed);
  } else if (AppConstants.platform == "win") {
    // Drawn at the sizes Windows shows, so that it does not scale them.
    windowIcon ??= Promise.all(
      [16, 32].map(size => badgedIcon(win, Math.round(size * win.devicePixelRatio), badge).then(decodedImage))
    );
    windowIcon
      .then(([small, big]) => Cc["@mozilla.org/windows-ui-utils;1"].getService(Ci.nsIWindowsUIUtils).setWindowIcon(win, small, big))
      .catch(failed);
  } else {
    windowIcon ??= badgedIcon(win, 128, badge).then(writeIcon);
    windowIcon.then(path => win.document.documentElement.setAttribute("icon", path)).catch(failed);
  }
}

let dockBadge = null;
let windowIcon = null;

// The app's icon with the badge on it. The icon is the one GTK loads from
// chrome/icons/default; on Windows, where the window icon is a resource of the
// executable, the logo of the Start tile.
async function badgedIcon(win, size, text) {
  const chrome = Services.dirsvc.get("AChrom", Ci.nsIFile).path;
  const icon = new win.Image();
  icon.src = PathUtils.toFileURI(
    AppConstants.platform == "win"
      ? PathUtils.join(PathUtils.parent(chrome), "VisualElements", "VisualElements_150.png")
      : PathUtils.join(chrome, "icons", "default", "default128.png")
  );
  await icon.decode();
  return badgeCanvas(win, size, ctx => {
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(icon, 0, 0, size, size);
    drawBadge(ctx, size, text, 0.62, 0);
  });
}

// The badge: at most three characters, white and bold, on a dark plate in the
// bottom right corner, `plateHeight` of the icon's side high and `inset` of it
// from the edges. The plate is as wide as the text needs, at least a square; the
// logo stays visible above it. Text too wide for the icon is drawn narrower,
// down to 70%, and only then smaller. AliasMode Chromium draws the same
// (aliasmode_profile_badge.h).
function drawBadge(ctx, side, text, plateHeight, inset) {
  text = [...text.trim()].slice(0, 3).join("");
  const edge = side - Math.round(side * inset);
  const widest = 2 * edge - side;
  const height = Math.round(side * plateHeight);
  const padding = height * 0.1;
  const font = px => `bold ${px}px system-ui, sans-serif`;

  // Measured large, because small sizes may be rounded to whole pixels.
  ctx.font = font(100);
  const ink = string => {
    const m = ctx.measureText(string);
    return [m.actualBoundingBoxLeft + m.actualBoundingBoxRight, m.actualBoundingBoxAscent + m.actualBoundingBoxDescent];
  };
  const [textWidth, textHeight] = ink(text);
  // Text without a tall character is drawn at the size of the digits.
  let px = (100 * height * 0.76) / Math.max(textHeight, ink("0")[1]);
  let scaleX = Math.min(1, (widest - 2 * padding) / ((textWidth * px) / 100));
  if (scaleX < 0.7) {
    px *= scaleX / 0.7;
    scaleX = 0.7;
  }
  const width = Math.min(widest, Math.max(height, Math.ceil((textWidth * px * scaleX) / 100 + 2 * padding)));

  ctx.fillStyle = "#26252d";
  ctx.beginPath();
  ctx.roundRect(edge - width, edge - height, width, height, height * 0.24);
  ctx.fill();

  ctx.font = font(px);
  ctx.fillStyle = "white";
  const m = ctx.measureText(text);
  ctx.translate(edge - width / 2, edge - height / 2);
  ctx.scale(scaleX, 1);
  ctx.fillText(
    text,
    (m.actualBoundingBoxLeft - m.actualBoundingBoxRight) / 2,
    (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2
  );
}

// A size x size canvas drawn in the browser window's own document.
function badgeCanvas(win, size, draw) {
  const canvas = win.document.createElementNS(HTML_NS, "canvas");
  canvas.width = canvas.height = size;
  draw(canvas.getContext("2d"));
  return canvas;
}

// Windows and macOS take an icon only once its frames are decoded
// (NS_ERROR_NOT_AVAILABLE before), so the image is fetched decoded.
function decodedImage(canvas) {
  const uri = Services.io.newURI(canvas.toDataURL("image/png"));
  const channel = Services.io.newChannelFromURI(
    uri,
    null,
    Services.scriptSecurityManager.getSystemPrincipal(),
    null,
    Ci.nsILoadInfo.SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL,
    Ci.nsIContentPolicy.TYPE_IMAGE
  );
  return ChromeUtils.fetchDecodedImage(uri, channel);
}

// GTK loads a window icon from a file. It is kept in the profile, one per
// profile, and rewritten at each launch.
async function writeIcon(canvas) {
  const png = await new Promise(resolve => canvas.toBlob(resolve, "image/png"));
  const path = PathUtils.join(PathUtils.profileDir, "aliasmode-window-icon.png");
  await IOUtils.write(path, new Uint8Array(await png.arrayBuffer()));
  return path;
}

function addDebugListeners(win) {
  if (!ChromeUtils.isCamouDebug()) {
    return;
  }
  debug("Debug mode ON.");
  win.gBrowser.addTabsProgressListener({
    onLocationChange(aBrowser, aWebProgress, aRequest, aLocation) {
      if (aBrowser === win.gBrowser.selectedBrowser) {
        debug("URL changed to: " + aLocation.spec);
      }
    },
  });
  win.gURLBar?.addEventListener("change", () => debug("URL bar value changed to: " + win.gURLBar.value));
}

function addCursorFollower(win) {
  // Debugging aid only: a visible automation cue, so opt-in (showcursor=true).
  if (!ChromeUtils.camouGetBool("showcursor", false)) {
    return;
  }
  const doc = win.document;
  const dot = doc.createElement("div");
  dot.id = "cursor-highlighter";
  dot.style.cssText = `
    position: fixed; width: 10px; height: 10px; background-color: rgba(255,105,105,0.8);
    border-radius: 50%; pointer-events: none; z-index: 2147483647; transform: translate(-50%, -50%);
    box-shadow: 0 0 0 5px rgba(255,105,105,0.5), 0 0 0 10px rgba(255,105,105,0.3), 0 0 0 15px rgba(255,105,105,0.1);
  `;
  doc.documentElement.appendChild(dot);
  win.addEventListener("mousemove", e => {
    dot.style.left = `${e.clientX}px`;
    dot.style.top = `${e.clientY}px`;
  });
}

function applyAcceptLanguages() {
  const list = ChromeUtils.camouGetString("locale:all");
  if (list) {
    Services.prefs.setCharPref("intl.accept_languages", list);
    return;
  }
  const language = ChromeUtils.camouGetString("locale:language");
  const region = ChromeUtils.camouGetString("locale:region");
  const locale =
    ChromeUtils.camouGetString("navigator.language") ||
    (language && region ? `${language}-${region}` : "");
  if (!locale) {
    return;
  }
  const spoken = new Intl.Locale(locale).language;
  if (spoken === new Intl.Locale(Services.locale.appLocaleAsBCP47).language) {
    // The browser runs in this language, so it has the list of Firefox's own build of it: a German
    // one asks for "de, en-US, en", and no build for "de-DE, de".
    Services.prefs.clearUserPref("intl.accept_languages");
  } else {
    // Firefox has no build of this language: its user has an English one and added the language.
    const languages = [...new Set([locale, spoken, "en-US", "en"])].join(", ");
    Services.prefs.setCharPref("intl.accept_languages", languages);
  }
}

export const CamoufoxWindow = {
  onStartup() {
    applyAcceptLanguages();
  },

  // Called from gBrowserInit.onLoad() with the window. The category's jsGlobal
  // is consumed by BrowserUtils.callModulesFromCategory, not passed on.
  onWindowLoad(win) {
    for (const step of [applyWindowSize, applyWindowLabel, applyWindowBadge, addDebugListeners, addCursorFollower]) {
      try {
        step(win);
      } catch (e) {
        debug(`CamoufoxWindow ${step.name} failed: ${e}`);
      }
    }
    installAddons();
    importCertificates();
  },
};
