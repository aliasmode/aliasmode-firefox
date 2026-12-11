/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// Camoufox's per-window and startup work. It lives here rather than in
// browser-init.js because chrome://browser/content/ is content-accessible: a page
// can load that file and read its functions back, so it must stay byte-identical
// to stock. Registered by category entries in camoufox-window-module.patch.

const lazy = {};
ChromeUtils.defineESModuleGetters(lazy, {
  AddonManager: "resource://gre/modules/AddonManager.sys.mjs",
  FileUtils: "resource://gre/modules/FileUtils.sys.mjs",
});

// Default-branch prefs are never written to prefs.js, so they reset every launch.
const ADDONS_INSTALLED_PREF = "camoufox.addons.installed";
const CERTS_IMPORTED_PREF = "camoufox.certificates.imported";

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
  // The window manager places a window when it maps it, after load, so the
  // position is held through startup as the size is. A move is only ever
  // made to a normal window: moving a fullscreen or maximized one restores it.
  const deadline = Date.now() + 5000;
  const place = () => {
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
  const platform = ChromeUtils.camouGetString("navigator.platform") || "";
  const offset = platform.startsWith("Win") ? 48 : platform.startsWith("Mac") ? 76 : 0;
  return { width, height: height - offset };
}

// The real available area of the screen the window is on, in the window's CSS
// pixels. window.screen reports the claimed screen, also to chrome code.
function realAvailRect(win) {
  const screen = Cc["@mozilla.org/gfx/screenmanager;1"]
    .getService(Ci.nsIScreenManager)
    .screenForRect(win.screenX, win.screenY, win.outerWidth, win.outerHeight);
  const [x, y, width, height] = [{}, {}, {}, {}];
  screen.GetAvailRectDisplayPix(x, y, width, height);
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

// Keeps the window inside the claimed screen once the startup hold in
// applyWindowSize is over (holding() turns false): a resize past the claimed
// available area is undone, and a maximize on a real screen larger than the
// claimed one gives the claimed available area instead. Fullscreen covers the
// real screen and is left alone, so video keeps playing.
function keepInsideClaimedScreen(win, holding = () => false) {
  const avail = claimedAvailSize();
  if (!avail) {
    return;
  }
  // The window a maximize gave on a screen larger than the claimed one, and
  // the window before it.
  let maximized = null;
  // A size the window manager refuses is not asked for again.
  let refused = "";
  let busy = false;
  const bounds = () => ({ x: win.screenX, y: win.screenY, width: win.outerWidth, height: win.outerHeight });
  const place = b => {
    win.moveTo(b.x, b.y);
    win.resizeTo(b.width, b.height);
  };
  const near = (a, b) => ["x", "y", "width", "height"].every(k => Math.abs(a[k] - b[k]) <= 2);
  const fitMaximized = () => {
    const real = realAvailRect(win);
    // On a screen no larger than the claimed one the window stays maximized.
    // Not a macOS identity's on Windows: a maximized window there reaches past
    // the screen by its resize border on every side (screenX -8, and an outer
    // size 16 more than the available area), and a Mac's zoomed window is its
    // available area. It gets that area as a normal window, as below.
    const borderShows =
      Services.appinfo.OS === "WINNT" &&
      (ChromeUtils.camouGetString("navigator.platform") || "").startsWith("Mac");
    if (!borderShows && real.width <= avail.width && real.height <= avail.height) {
      return;
    }
    // On a larger screen it gets what a maximize gives on the claimed screen,
    // its whole available area, here at the corner of the real one. Maximizing
    // that window again puts back the window from before, as a restore does.
    win.restore();
    const before = bounds();
    if (maximized && near(before, maximized.window)) {
      place(maximized.before);
      maximized = null;
      return;
    }
    maximized = {
      window: { x: real.x, y: real.y, width: Math.min(real.width, avail.width), height: Math.min(real.height, avail.height) },
      before,
    };
    place(maximized.window);
  };
  const fitNormal = () => {
    if (holding()) {
      return;
    }
    // A resize past the claimed screen is undone.
    const width = Math.min(win.outerWidth, avail.width);
    const height = Math.min(win.outerHeight, avail.height);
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
  const run = (state, step) => {
    if (busy || win.closed || win.fullScreen || win.windowState !== state) {
      return;
    }
    busy = true;
    try {
      step();
    } finally {
      busy = false;
    }
  };
  let maximizePending = false;
  const fit = () => {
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
  // for a window a page opened: stock gives it the size its window.open()
  // features ask for.
  const appWindow = win.docShell.treeOwner
    .QueryInterface(Ci.nsIInterfaceRequestor)
    .getInterface(Ci.nsIAppWindow);
  if (appWindow.initialOpenWindowInfo) {
    keepInsideClaimedScreen(win);
    return;
  }
  applyWindowPosition(win);
  // AliasMode: the identity's size is the first size only, and never more
  // than its screen.
  const avail = claimedAvailSize();
  const outerWidth = Math.min(ChromeUtils.camouGetInt("window.outerWidth"), avail?.width ?? Infinity);
  const outerHeight = Math.min(ChromeUtils.camouGetInt("window.outerHeight"), avail?.height ?? Infinity);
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
  // The label leads the OS window title (taskbar, window switcher), so a user
  // can tell profiles apart. Only the browser window's own title changes; a
  // page's document.title is untouched.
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
  let camouLocale =
    ChromeUtils.camouGetString("locale:all") || ChromeUtils.camouGetString("navigator.language");
  if (!camouLocale) {
    const language = ChromeUtils.camouGetString("locale:language");
    const region = ChromeUtils.camouGetString("locale:region");
    if (language && region) {
      camouLocale = language + "-" + region + ", " + language;
    }
  }
  if (camouLocale) {
    Services.prefs.setCharPref("intl.accept_languages", camouLocale);
  }
}

export const CamoufoxWindow = {
  onStartup() {
    applyAcceptLanguages();
  },

  // Called from gBrowserInit.onLoad() with the window. The category's jsGlobal
  // is consumed by BrowserUtils.callModulesFromCategory, not passed on.
  onWindowLoad(win) {
    for (const step of [applyWindowSize, applyWindowLabel, addDebugListeners, addCursorFollower]) {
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
