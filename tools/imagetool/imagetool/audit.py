"""Image report: what is actually inside a system image, and what can be changed.

Used by `imagetool audit` and by the desktop app's *Tools → Image report* so a user
can see, on their own Root.vhd, which of the customisable pieces exist before
touching anything.
"""

import os

PROPS_OF_INTEREST = (
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.display.id",
    "ro.product.model",
    "ro.product.manufacturer",
    "ro.product.device",
    "ro.product.locale",
    "ro.sf.lcd_density",
    "qemu.sf.lcd_density",
    "ro.debuggable",
    "ro.secure",
    "ro.hardware",
    "ro.board.platform",
    "dalvik.vm.heapsize",
)

INTERESTING = (
    ("/system/build.prop", "system property overrides"),
    ("/system/etc/hosts", "DNS / ad blocking"),
    ("/system/etc/permissions", "privileged permission allowlists"),
    ("/system/etc/init.d", "init scripts (only run if the kernel supports it)"),
    ("/system/media/bootanimation.zip", "boot animation"),
    ("/system/fonts", "fonts"),
    ("/system/media/audio", "ringtones / alarms / notifications"),
    ("/system/app", "system apps"),
    ("/system/priv-app", "privileged apps (launchers, core services)"),
    ("/product/app", "product apps"),
    ("/vendor/etc", "vendor configuration"),
    ("/system/bin/su", "root binary"),
    ("/system/xbin/su", "root binary (xbin)"),
)


def _human(size):
    value = float(size or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def _prefix(session):
    return getattr(session, "system_prefix", "") or ""


BUILD_PROP_PATHS = ("/system/build.prop", "/system/system/build.prop", "/vendor/build.prop")


def _read_props(session):
    props = {}
    if session.iso is not None:
        return props
    path = None
    for candidate in BUILD_PROP_PATHS:
        full = _prefix(session) + candidate
        try:
            if session.fs.resolve(full) is not None:
                path = full
                break
        except Exception:
            continue
    if path is None:
        return props
    try:
        data = session.read_text(path, limit=512 * 1024)
        text = data.get("text") or ""
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() in PROPS_OF_INTEREST:
                props[key.strip()] = value.strip()
    except Exception:
        pass
    return props


def _count_children(session, path):
    try:
        return len([e for e in session.list_dir(path) if e["type"] == "dir"])
    except Exception:
        return 0


def audit(session) -> dict:
    state = session.state()
    stats = state.get("stats", {})
    report = {
        "path": state.get("path"),
        "name": os.path.basename(state.get("path") or ""),
        "container": state.get("container"),
        "size": stats.get("total_bytes", 0),
        "free": stats.get("free_bytes", 0),
        "block_size": stats.get("block_size", 0),
        "features": stats.get("features", []),
        "writable": state.get("writable", False),
        "exists": [],
        "props": {},
        "packages": {},
        "hosts_entries": 0,
        "fonts": 0,
        "bloat_items": 0,
        "bloat_bytes": 0,
        "notes": [],
    }
    if session.iso is not None:
        report["notes"].append("ISO9660 image: browsing and extraction only.")
        return report

    prefix = _prefix(session)
    report["system_root"] = prefix + "/system"
    for path, description in INTERESTING:
        full = prefix + path
        try:
            info = session.fs.stat(full)
        except Exception:
            info = None
        if info:
            report["exists"].append({
                "path": full,
                "description": description,
                "type": info["type"],
                "size": info.get("size", 0),
            })

    report["props"] = _read_props(session)
    for path in (prefix + "/system/app", prefix + "/system/priv-app",
                 prefix + "/product/app", prefix + "/system_ext/app"):
        count = _count_children(session, path)
        if count:
            report["packages"][path] = count
    try:
        report["fonts"] = len(session.list_dir(prefix + "/system/fonts"))
    except Exception:
        report["fonts"] = 0
    try:
        hosts = session.read_text(prefix + "/system/etc/hosts",
                                  limit=2 * 1024 * 1024).get("text") or ""
        report["hosts_entries"] = len([line for line in hosts.splitlines()
                                       if line.strip() and not line.strip().startswith("#")])
    except Exception:
        report["hosts_entries"] = 0
    try:
        scan = session.scan()
        report["bloat_items"] = len(scan["items"])
        report["bloat_bytes"] = scan["total"]
    except Exception:
        pass

    free = report["free"]
    if free and free < 32 * 1024 * 1024:
        report["notes"].append(
            f"Only {_human(free)} free: adding files needs free blocks, so keep additions small.")
    if report["hosts_entries"] <= 2:
        report["notes"].append(
            "hosts is untouched — replacing it is the safest, biggest win against ads.")
    if not report["props"].get("ro.sf.lcd_density"):
        report["notes"].append(
            "no ro.sf.lcd_density in build.prop: density is set elsewhere (or by the emulator).")
    return report


def format_report(report: dict) -> str:
    lines = []
    lines.append(f"IMAGE      {report['name']}  ({report['container']})")
    if report.get("system_root"):
        lines.append(f"ANDROID    {report['system_root']}")
    if report["size"]:
        lines.append(f"           {_human(report['size'])} total · {_human(report['free'])} free · "
                     f"{_human(report['block_size'])} blocks")
    if report.get("features"):
        lines.append(f"FEATURES   {', '.join(report['features'])}")
    if report.get("notes"):
        lines.append("")
        lines.append("NOTES")
        for note in report["notes"]:
            lines.append("  · " + note)
    if report["exists"]:
        lines.append("")
        lines.append("PRESENT ON THIS IMAGE")
        for item in report["exists"]:
            size = "dir" if item["type"] == "dir" else _human(item["size"])
            lines.append(f"  {item['path']:<38} {size:>10}   {item['description']}")
    if report["props"]:
        lines.append("")
        lines.append("BUILD.PROP")
        for key in PROPS_OF_INTEREST:
            if key in report["props"]:
                lines.append(f"  {key:<28} {report['props'][key]}")
    if report["packages"]:
        lines.append("")
        lines.append("PACKAGES")
        for path, count in report["packages"].items():
            lines.append(f"  {path:<38} {count} folder(s)")
    lines.append("")
    lines.append("CHANGEABLE NOW")
    lines.append(f"  hosts entries            {report['hosts_entries']}")
    lines.append(f"  fonts                    {report['fonts']}")
    lines.append(f"  debloat candidates       {report['bloat_items']} "
                 f"({_human(report['bloat_bytes'])} reclaimable)")
    return "\n".join(lines)
