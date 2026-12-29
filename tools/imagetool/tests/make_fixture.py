#!/usr/bin/env python3
"""Builds a throwaway Android-like ext4 image for the tests and the GUI smoke test."""

import os
import subprocess
import sys


def find_tool(name):
    for base in ("", "/sbin/", "/usr/sbin/", "/usr/local/sbin/"):
        path = os.path.join(base, name) if base else name
        from shutil import which
        if which(path) or os.path.exists(path):
            return which(path) or path
    return None


def build(path: str, size_mb: int = 128, bulk: int = 0) -> bool:
    mkfs, debugfs = find_tool("mkfs.ext4"), find_tool("debugfs")
    if not (mkfs and debugfs):
        print("e2fsprogs not available; cannot build a fixture", file=sys.stderr)
        return False
    with open(path, "wb") as handle:
        handle.truncate(size_mb * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", path],
                   check=True, capture_output=True)
    payload = os.path.join(os.path.dirname(path), "payload.txt")
    with open(payload, "w") as handle:
        handle.write("armora self test payload\n" * 4)
    script = os.path.join(os.path.dirname(path), "fixture.cmds")
    lines = [
        "mkdir /system",
        "mkdir /system/app",
        "mkdir /system/etc",
        f"write {payload} /system/etc/hosts",
        "mkdir /system/priv-app",
        "mkdir /product",
        "mkdir /product/app",
    ]
    for package in ("Chrome", "YouTube", "Gmail", "Maps"):
        lines += [f"mkdir /system/app/{package}",
                  f"write {payload} /system/app/{package}/{package}.apk"]
    for package in ("Settings", "SystemUI", "PackageInstaller"):
        lines += [f"mkdir /system/priv-app/{package}",
                  f"write {payload} /system/priv-app/{package}/{package}.apk"]
    lines += ["mkdir /product/app/Photos", f"write {payload} /product/app/Photos/Photos.apk"]
    for index in range(bulk):
        lines += [f"mkdir /system/app/Bulk{index}",
                  f"write {payload} /system/app/Bulk{index}/Bulk{index}.apk"]
    with open(script, "w") as handle:
        handle.write("\n".join(lines) + "\n")
    subprocess.run([debugfs, "-w", "-f", script, path], check=True, capture_output=True)
    return True


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "fixture.img"
    sys.exit(0 if build(target) else 1)
