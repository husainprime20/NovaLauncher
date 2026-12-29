"""Debloat knowledge: what is safe to delete from an Android system image.

The list is deliberately conservative and rule-based: a candidate is matched by the
directory name under an app folder (``/system/app/<name>``), so it works on any
image regardless of Android version. Each candidate carries a risk level and a note,
because "debloat" is not the same thing as "delete everything you do not recognise".
"""

import fnmatch

# Where Android keeps its packages, relative to the image's "android root". That root
# is usually empty (`/system/...`), but BlueStacks images nest everything under
# `/android/system/...`, so the prefix is detected per image (see detect_system_prefix).
SYSTEM_SUBDIRS = (
    "/system/app",
    "/system/priv-app",
    "/product/app",
    "/product/priv-app",
    "/vendor/app",
    "/system_ext/app",
    "/system_ext/priv-app",
)

APP_DIRS = SYSTEM_SUBDIRS  # kept for callers that assume the plain layout


def app_dirs(prefix: str = "") -> tuple:
    prefix = (prefix or "").rstrip("/")
    return tuple(prefix + sub for sub in SYSTEM_SUBDIRS)


PREFIX_CANDIDATES = ("", "/android", "/root", "/bluestacks", "/bs", "/system_root", "/mnt")


def detect_system_prefix(fs) -> str:
    """Finds where `/system` actually lives inside the image."""
    best = None
    for prefix in PREFIX_CANDIDATES:
        score = 0
        for probe in ("/system/app", "/system/priv-app", "/system/build.prop",
                      "/system/etc/hosts", "/system/framework"):
            try:
                if fs.resolve(prefix + probe) is not None:
                    score += 1
            except Exception:
                pass
        if score and (best is None or score > best[1]):
            best = (prefix, score)
    if best and best[1] >= 2:
        return best[0]
    if best:
        return best[0]
    # Last resort: one level deep, e.g. /something/system/app
    try:
        for entry in fs.list_dir(2):
            if entry["type"] != "dir":
                continue
            candidate = "/" + entry["name"]
            if fs.resolve(candidate + "/system") is not None:
                return candidate
    except Exception:
        pass
    return ""

RISK_SAFE = "safe"
RISK_CAUTION = "caution"
RISK_RISKY = "risky"


class Candidate:
    __slots__ = ("key", "title", "category", "risk", "note", "paths", "size")

    def __init__(self, key, title, category, risk, note):
        self.key = key
        self.title = title
        self.category = category
        self.risk = risk
        self.note = note
        self.paths = []
        self.size = 0

    def as_dict(self):
        return {
            "key": self.key,
            "title": self.title,
            "category": self.category,
            "risk": self.risk,
            "note": self.note,
            "paths": self.paths,
            "size": self.size,
        }


# name pattern -> (title, category, risk, note)
RULES = {
    # --- advertising / telemetry that ships on emulator images
    "bluestacks*": ("BlueStacks helper", "telemetry", RISK_SAFE,
                    "Emulator helper app; the launcher does not use it."),
    "bstk*": ("BlueStacks service", "telemetry", RISK_SAFE, "Emulator service stub."),
    "bst*": ("BlueStacks component", "telemetry", RISK_CAUTION, "Emulator component."),
    "*analytics*": ("Analytics service", "telemetry", RISK_CAUTION,
                    "Third-party analytics; removing it only loses crash reports."),
    "*telemetry*": ("Telemetry service", "telemetry", RISK_CAUTION,
                    "Usage reporting; safe on a personal image."),
    "*benchmark*": ("Benchmark stub", "telemetry", RISK_SAFE, "Vendor benchmark hook."),

    # --- Google apps that a kiosk / debloated image does not need
    "Chrome": ("Chrome", "google", RISK_CAUTION,
               "Browser. Removing it breaks WebView-less sign-in flows."),
    "YouTube": ("YouTube", "google", RISK_SAFE, "Streaming app."),
    "PlayGames": ("Google Play Games", "google", RISK_SAFE, "Game services overlay."),
    "PlayMovies*": ("Google TV / Play Movies", "google", RISK_SAFE, "Video store."),
    "PlayMusic*": ("Play Music", "google", RISK_SAFE, "Discontinued music app."),
    "Videos": ("Google Videos", "google", RISK_SAFE, "Local video player."),
    "Gmail": ("Gmail", "google", RISK_SAFE, "Mail client."),
    "Maps": ("Google Maps", "google", RISK_SAFE, "Maps app."),
    "Drive": ("Google Drive", "google", RISK_SAFE, "Cloud storage client."),
    "Photos": ("Google Photos", "google", RISK_SAFE, "Photo backup client."),
    "Duo": ("Google Meet / Duo", "google", RISK_SAFE, "Video calling."),
    "Calendar": ("Google Calendar", "google", RISK_SAFE, "Calendar app."),
    "Keep": ("Google Keep", "google", RISK_SAFE, "Notes app."),
    "Books": ("Google Play Books", "google", RISK_SAFE, "Ebook reader."),
    "News*": ("Google News", "google", RISK_SAFE, "News feed."),
    "Chrome*": ("Chrome (variant)", "google", RISK_CAUTION, "Browser variant."),

    # --- AOSP apps most people never open
    "BasicDreams": ("Basic dreams screensaver", "aosp", RISK_SAFE,
                    "Screensaver; unused on a launcher-driven image."),
    "WallpaperBackup": ("Wallpaper backup", "aosp", RISK_SAFE, "Legacy helper."),
    "BookmarkProvider": ("Bookmark provider", "aosp", RISK_SAFE, "Browser bookmark store."),
    "Browser2": ("AOSP Browser", "aosp", RISK_SAFE, "Legacy browser."),
    "QuickSearchBox": ("Quick search box", "aosp", RISK_CAUTION,
                       "Search UI; the launcher has its own search."),
    "CalendarProvider": ("Calendar provider", "aosp", RISK_RISKY,
                         "Removing a provider can crash apps that query it."),
    "PrintSpooler": ("Print spooler", "aosp", RISK_SAFE, "Printing service."),
    "PrintRecommendationService": ("Print recommendations", "aosp", RISK_SAFE,
                                   "Suggests print apps."),
    "UserDictionaryProvider": ("User dictionary", "aosp", RISK_CAUTION,
                               "Keyboard dictionary provider."),
    "SimToolkit": ("SIM toolkit", "aosp", RISK_SAFE, "Carrier SIM menu; no modem in an emulator."),
    "Stk": ("SIM toolkit (Stk)", "aosp", RISK_SAFE, "Carrier SIM menu."),
    "Email": ("AOSP Email", "aosp", RISK_SAFE, "Legacy mail client."),
    "Gallery*": ("AOSP Gallery", "aosp", RISK_CAUTION, "Gallery; the launcher does not use it."),
    "SoundRecorder": ("Sound recorder", "aosp", RISK_SAFE, "Voice recorder."),
    "Music": ("AOSP Music", "aosp", RISK_SAFE, "Local music player."),
    "DeskClock": ("Desk clock", "aosp", RISK_SAFE, "Alarm/clock app; Armora draws its own clock."),
    "Camera2": ("AOSP Camera", "aosp", RISK_CAUTION, "Camera app; the emulator has no camera."),


    # --- what an actual BlueStacks Pie64 image ships (seen on Root.vhd)
    "com.bluestacks.BstCommandProcessor": ("BlueStacks command bridge", "emulator", RISK_CAUTION,
                                          "Host<->guest bridge: install windows and the sidebar use it."),
    "com.bluestacks.settings": ("BlueStacks settings", "emulator", RISK_CAUTION,
                                "Emulator settings panel."),
    "com.bluestacks.*": ("BlueStacks component", "emulator", RISK_CAUTION,
                         "BlueStacks integration; test by renaming the .apk to .apk.off first."),
    "VpnDialogs": ("VPN dialogs", "aosp", RISK_SAFE, "Only shows VPN consent dialogs."),
    "StatementService": ("Statement service", "aosp", RISK_SAFE, "Text-classification helper."),
    "Provision": ("Setup provisioning", "aosp", RISK_SAFE, "First-boot setup helper; already done."),
    "SettingsIntelligence": ("Settings search", "aosp", RISK_SAFE, "Settings search index."),
    "ProxyHandler": ("Proxy handler", "aosp", RISK_SAFE, "Proxy configuration helper."),
    "CarrierConfig": ("Carrier config", "aosp", RISK_SAFE, "No SIM in an emulator."),
    "LiveWallpapersPicker": ("Live wallpaper picker", "aosp", RISK_SAFE, "Live wallpapers UI."),
    "HTMLViewer": ("HTML viewer", "aosp", RISK_SAFE, "Tiny HTML preview activity."),
    "Traceur": ("Traceur (systrace)", "aosp", RISK_SAFE, "Performance tracing tool."),
    "SimAppDialog": ("SIM app dialog", "aosp", RISK_SAFE, "No SIM in an emulator."),
    "CarrierDefaultApp": ("Carrier default app", "aosp", RISK_SAFE, "No SIM in an emulator."),
    "CompanionDeviceManager": ("Companion devices", "aosp", RISK_SAFE, "Wearable pairing."),
    "DocumentsUI": ("Files / document picker", "aosp", RISK_CAUTION,
                    "Many apps open files through it; keep unless you are sure."),
    "DownloadProvider": ("Download provider", "aosp", RISK_CAUTION, "Play Store downloads need it."),
    "DownloadProviderUi": ("Download UI", "aosp", RISK_CAUTION, "Part of the download stack."),
    "DefaultContainerService": ("Container service", "core", RISK_RISKY,
                                "Unpacks APKs on install — removing breaks installing apps."),
    "ExtServices": ("Ext services", "core", RISK_RISKY, "Text/notification intelligence used by the framework."),
    "InputDevices": ("Input devices", "core", RISK_RISKY, "Input device framework."),
    "StorageManager": ("Storage manager", "core", RISK_RISKY, "Storage framework."),
    "FusedLocation": ("Fused location", "aosp", RISK_CAUTION, "Location provider; apps that need GPS break."),
    "ContactsProvider": ("Contacts provider", "aosp", RISK_RISKY, "Apps crash when a provider they query is missing."),
    "CalendarProvider": ("Calendar provider", "aosp", RISK_RISKY, "Same: other apps query it."),
    "TelephonyProvider": ("Telephony provider", "core", RISK_RISKY, "The framework queries it at boot."),
    "LatinIME": ("LatinIME keyboard", "core", RISK_RISKY,
                 "Removing the only keyboard means you cannot type anywhere."),
    "KeyChain": ("KeyChain", "core", RISK_RISKY, "Credential store: VPNs, certificates, some logins."),
    "CaptivePortalLogin": ("Captive portal login", "aosp", RISK_CAUTION,
                           "Wi-Fi sign-in pages; some networks report 'no internet' without it."),
    "CertInstaller": ("Certificate installer", "aosp", RISK_CAUTION, "Installing user certificates."),
    "Camera2": ("Camera", "aosp", RISK_CAUTION, "Removing it kills the camera for every app."),
    "Gallery2": ("Gallery", "aosp", RISK_CAUTION, "Only if you use another photo app."),
    "WallpaperPicker": ("Wallpaper picker", "aosp", RISK_CAUTION, "Changing the wallpaper uses it."),

    # --- never remove
    "Settings*": ("Settings", "core", RISK_RISKY, "System settings — never remove."),
    "SystemUI*": ("System UI", "core", RISK_RISKY, "Status bar and navigation — never remove."),
    "Launcher*": ("System launcher", "core", RISK_RISKY,
                  "The stock launcher. Removing it is fine only after Armora is the default."),
    "PermissionController*": ("Permission controller", "core", RISK_RISKY, "Runtime permissions."),
    "PackageInstaller*": ("Package installer", "core", RISK_RISKY, "APK installation."),
    "Shell": ("Shell", "core", RISK_RISKY, "ADB shell."),
    "MediaProvider": ("Media provider", "core", RISK_RISKY, "Media database."),
    "ExternalStorageProvider": ("Storage provider", "core", RISK_RISKY, "SD card access."),
}

CATEGORIES = {
    "telemetry": "Telemetry & emulator bloat",
    "google": "Google apps",
    "aosp": "AOSP apps",
    "core": "Core system (do not remove)",
}


def _match(name: str):
    for pattern, meta in RULES.items():
        if fnmatch.fnmatchcase(name, pattern):
            return pattern, meta
    return None, None


def _dir_size(fs, path: str, depth: int = 0) -> int:
    if depth > 4:
        return 0
    total = 0
    try:
        entries = fs.list_dir(fs.resolve(path))
    except Exception:
        return 0
    for entry in entries:
        child = path.rstrip("/") + "/" + entry["name"]
        if entry["type"] == "dir":
            total += _dir_size(fs, child, depth + 1)
        else:
            try:
                total += fs.stat(child)["size"]
            except Exception:
                pass
    return total


def scan(fs, prefix: str = "") -> list:
    """Returns every bloat candidate that actually exists on this image."""
    found = {}
    for base in app_dirs(prefix):
        if fs.resolve(base) is None:
            continue
        try:
            entries = fs.list_dir(fs.resolve(base))
        except Exception:
            continue
        for entry in entries:
            name = entry["name"]
            pattern, meta = _match(name)
            if pattern is None:
                continue
            title, category, risk, note = meta
            path = base.rstrip("/") + "/" + name
            key = path
            if key in found:
                continue
            candidate = Candidate(key, title, category, risk, note)
            candidate.paths = [path]
            candidate.size = _dir_size(fs, path)
            found[key] = candidate
    return sorted(found.values(), key=lambda c: (c.category, c.title.lower()))
