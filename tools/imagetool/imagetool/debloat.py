"""Debloat knowledge: what is safe to delete from an Android system image.

The list is deliberately conservative and rule-based: a candidate is matched by the
directory name under an app folder (``/system/app/<name>``), so it works on any
image regardless of Android version. Each candidate carries a risk level and a note,
because "debloat" is not the same thing as "delete everything you do not recognise".
"""

import fnmatch

APP_DIRS = (
    "/system/app",
    "/system/priv-app",
    "/product/app",
    "/product/priv-app",
    "/vendor/app",
    "/system_ext/app",
    "/system_ext/priv-app",
)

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


def scan(fs) -> list:
    """Returns every bloat candidate that actually exists on this image."""
    found = {}
    for base in APP_DIRS:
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
