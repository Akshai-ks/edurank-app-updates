/**
 * Guarded Capacitor native enhancements for EduRank Android APKs.
 * Every export is a safe no-op in standard web browsers (Capacitor.isNativePlatform() === false).
 */

export function isCapacitorNative() {
  return Boolean(
    typeof window !== "undefined" &&
      window.Capacitor &&
      typeof window.Capacitor.isNativePlatform === "function" &&
      window.Capacitor.isNativePlatform()
  );
}

function getPlugin(name) {
  if (!isCapacitorNative()) return null;
  return window.Capacitor?.Plugins?.[name] || null;
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || "");
      const idx = result.indexOf(",");
      if (idx === -1) {
        reject(new Error("Failed to encode downloaded file."));
        return;
      }
      resolve(result.slice(idx + 1));
    };
    reader.onerror = () => reject(new Error("Unable to read downloaded file data."));
    reader.readAsDataURL(blob);
  });
}

function sanitizeFilename(name) {
  const clean = String(name || "edurank_download")
    .replace(/[^A-Za-z0-9._-]/g, "_")
    .replace(/_+/g, "_");
  return clean || "edurank_download";
}

/**
 * Save a downloaded Blob (PDF certificate, Excel template, error report)
 * on Android via @capacitor/filesystem and open the system share/open sheet.
 */
export async function saveAndOpenNativeFile(blob, filename) {
  const Filesystem = getPlugin("Filesystem");
  const Share = getPlugin("Share");
  if (!Filesystem) {
    throw new Error("Native file storage plugin is unavailable.");
  }

  const safeName = sanitizeFilename(filename);
  const base64Data = await blobToBase64(blob);

  let savedUri = null;
  const targets = [
    { directory: "DOCUMENTS", path: `EduRank/${safeName}` },
    { directory: "CACHE", path: safeName },
  ];

  let lastErr = null;
  for (const target of targets) {
    try {
      const writeRes = await Filesystem.writeFile({
        path: target.path,
        data: base64Data,
        directory: target.directory,
        recursive: true,
      });
      savedUri = writeRes?.uri || null;
      if (!savedUri) {
        const uriRes = await Filesystem.getUri({
          path: target.path,
          directory: target.directory,
        });
        savedUri = uriRes?.uri || null;
      }
      if (savedUri) break;
    } catch (err) {
      lastErr = err;
    }
  }

  if (!savedUri) {
    throw new Error(lastErr?.message || "Could not save file to device storage.");
  }

  if (Share && typeof Share.share === "function") {
    try {
      await Share.share({
        title: safeName,
        url: savedUri,
        dialogTitle: `Open or Share ${safeName}`,
      });
    } catch (shareErr) {
      const msg = String(shareErr?.message || "").toLowerCase();
      // User dismissing the share sheet is not a download failure
      if (!msg.includes("cancel")) {
        throw new Error(shareErr?.message || "File saved, but unable to open share sheet.");
      }
    }
  }

  return savedUri;
}

export async function setNativePreference(key, value) {
  const Preferences = getPlugin("Preferences");
  if (!Preferences) return;
  try {
    await Preferences.set({ key, value: String(value) });
  } catch {
    // Non-fatal fallback; localStorage/sessionStorage already holds session
  }
}

export async function getNativePreference(key) {
  const Preferences = getPlugin("Preferences");
  if (!Preferences) return null;
  try {
    const res = await Preferences.get({ key });
    return res?.value ?? null;
  } catch {
    return null;
  }
}

export async function removeNativePreference(key) {
  const Preferences = getPlugin("Preferences");
  if (!Preferences) return;
  try {
    await Preferences.remove({ key });
  } catch {
    // ignore
  }
}

let _networkInitialized = false;
let _networkHandle = null;

function renderOfflineBanner(isConnected) {
  if (typeof document === "undefined") return;
  const existing = document.getElementById("edurank-offline-banner");
  if (isConnected) {
    if (existing) existing.remove();
    return;
  }
  if (existing) return;
  const banner = document.createElement("div");
  banner.id = "edurank-offline-banner";
  banner.setAttribute("role", "status");
  banner.style.cssText =
    "position:fixed;top:0;left:0;right:0;z-index:99998;background:#b91c1c;color:#ffffff;text-align:center;padding:0.45rem 0.75rem;font-size:0.85rem;font-weight:600;box-shadow:0 2px 6px rgba(0,0,0,0.2);";
  banner.textContent = "Offline mode — please check your internet connection.";
  document.body?.prepend(banner);
}

export function initNativeNetworkBanner() {
  if (_networkInitialized || !isCapacitorNative()) return;
  _networkInitialized = true;
  const Network = getPlugin("Network");
  if (!Network) return;

  Network.getStatus()
    .then((status) => renderOfflineBanner(Boolean(status?.connected)))
    .catch(() => {});

  if (typeof Network.addListener === "function") {
    Network.addListener("networkStatusChange", (status) => {
      renderOfflineBanner(Boolean(status?.connected));
    })
      .then((handle) => {
        _networkHandle = handle;
      })
      .catch(() => {});
    window.addEventListener(
      "pagehide",
      () => {
        if (_networkHandle && typeof _networkHandle.remove === "function") {
          _networkHandle.remove().catch(() => {});
          _networkHandle = null;
        }
      },
      { once: true }
    );
  }
}

export function hideNativeSplashWhenReady() {
  if (!isCapacitorNative() || window.__edurankSplashHidden) return;
  window.__edurankSplashHidden = true;
  const SplashScreen = getPlugin("SplashScreen");
  if (!SplashScreen || typeof SplashScreen.hide !== "function") return;
  const doHide = () => {
    SplashScreen.hide({ fadeOutDuration: 200 }).catch(() => {});
  };
  if (document.readyState === "complete" || document.readyState === "interactive") {
    requestAnimationFrame(doHide);
  } else {
    window.addEventListener("DOMContentLoaded", doHide, { once: true });
  }
}

if (isCapacitorNative()) {
  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", () => {
        initNativeNetworkBanner();
        hideNativeSplashWhenReady();
      }, { once: true });
    } else {
      initNativeNetworkBanner();
      hideNativeSplashWhenReady();
    }
  }
}
