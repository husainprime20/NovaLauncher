#!/usr/bin/env python3
"""Self-test: builds throwaway images and proves the filesystem stays valid.

Run with `python3 tests/selftest.py` from `tools/imagetool`. If `mkfs.ext4`,
`debugfs` and `e2fsck` are missing the ext4 section is skipped (Windows), but the
container, ISO and debloat checks still run.
"""

import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from imagetool.container import (build_dynamic_vhd, build_sparse, build_vdi,  # noqa: E402
                                 build_vhdx, open_image)
from imagetool.ext4 import Ext4  # noqa: E402
from imagetool.iso9660 import IsoImage  # noqa: E402
from imagetool import debloat  # noqa: E402
from imagetool.audit import audit, format_report  # noqa: E402
from imagetool.session import Session  # noqa: E402

FAILURES = []
SKIPS = []


def check(name, condition, detail=""):
    if condition:
        print(f"  ok   {name}")
    else:
        FAILURES.append(f"{name} {detail}".strip())
        print(f"  FAIL {name} {detail}")


def skip(name, why):
    SKIPS.append(name)
    print(f"  skip {name} ({why})")


def find_tool(name):
    for base in ("", "/sbin/", "/usr/sbin/", "/usr/local/sbin/"):
        path = shutil.which(base + name) if base else shutil.which(name)
        if path:
            return path
    return None


def build_ext4_fixture(root):
    mkfs = find_tool("mkfs.ext4")
    debugfs = find_tool("debugfs")
    e2fsck = find_tool("e2fsck")
    if not (mkfs and debugfs and e2fsck):
        skip("ext4 fixture", "e2fsprogs not installed")
        return None, None

    image = os.path.join(root, "fixture.img")
    with open(image, "wb") as handle:
        handle.truncate(128 * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", image],
                   check=True, capture_output=True)

    script = os.path.join(root, "debugfs.cmds")
    payload = os.path.join(root, "payload.txt")
    with open(payload, "w") as handle:
        handle.write("hello from the self test\n")
    with open(script, "w") as handle:
        handle.write("\n".join([
            "mkdir /system",
            "mkdir /system/app",
            "mkdir /system/app/Chrome",
            f"write {payload} /system/app/Chrome/Chrome.apk",
            "mkdir /system/priv-app",
            "mkdir /system/priv-app/Settings",
            f"write {payload} /system/priv-app/Settings/Settings.apk",
            "mkdir /system/etc",
            "write /etc/hostname /system/etc/hosts",
            "mkdir /product",
            "mkdir /product/app",
            "mkdir /product/app/YouTube",
            f"write {payload} /product/app/YouTube/YouTube.apk",
            "",
        ]))
    subprocess.run([debugfs, "-w", "-f", script, image], check=True, capture_output=True)
    return image, e2fsck


def fsck_clean(e2fsck, image):
    result = subprocess.run([e2fsck, "-fn", image], capture_output=True, text=True)
    output = result.stdout + result.stderr
    return ("Fix?" not in output and "WARNING" not in output), output


def test_ext4(root):
    print("ext4 read/write")
    image, e2fsck = build_ext4_fixture(root)
    if image is None:
        return
    with open_image(image, writable=True) as handle:
        fs = Ext4(handle, writable=True)
        stats = fs.stats()
        check("geometry", stats.block_size == 4096 and stats.total == 128 * 1024 * 1024)
        names = [e["name"] for e in fs.list_dir(2)]
        check("root listing", "system" in names and "product" in names, str(names))
        check("debloat finds Chrome",
              any(c.key.endswith("/Chrome") for c in debloat.scan(fs)))
        freed = fs.delete("/system/app/Chrome")
        check("delete returns inodes", freed >= 1, str(freed))
        fs.delete("/product/app/YouTube")
        fs.write_file_inplace("/system/etc/hosts", b"127.0.0.1 localhost\n")
        handle.flush()
    clean, output = fsck_clean(e2fsck, image)
    check("e2fsck clean after delete + rewrite", clean, output.strip().splitlines()[-1] if output else "")

    with open_image(image) as handle:
        fs = Ext4(handle)
        left = [e["name"] for e in fs.list_dir(fs.resolve("/system/app"))]
        check("deleted directory is gone", left == [], str(left))
        hosts = fs.read_file(fs.resolve("/system/etc/hosts"))
        check("in-place rewrite", hosts.startswith(b"127.0.0.1 localhost"))


def test_write_ops(root):
    """Add / mkdir / replace / rename / simplify must leave a valid filesystem."""
    print("ext4 write operations")
    image, e2fsck = build_ext4_fixture(root)
    if image is None:
        return
    with open_image(image, writable=True) as handle:
        fs = Ext4(handle, writable=True)
        ino = fs.add_file("/system/etc/added.txt", b"added by the self test\n" * 20)
        check("add file", ino > 0)
        fs.mkdir("/system/app/NewFolder")
        fs.add_file("/system/app/NewFolder/inner.bin", b"B" * 7000)
        fs.replace_file("/system/etc/hosts", b"127.0.0.1 localhost\n" * 60)
        fs.rename("/system/etc/added.txt", "renamed.txt")
        fs.chmod("/system/etc/hosts", 0o600)
        fs.delete("/product/app")
        handle.flush()
    clean, output = fsck_clean(e2fsck, image)
    check("e2fsck clean after add/mkdir/replace/rename/delete", clean,
          output.strip().splitlines()[-1] if output else "")
    with open_image(image) as handle:
        fs = Ext4(handle)
        names = [e["name"] for e in fs.list_dir(fs.resolve("/system/etc"))]
        check("renamed file present", "renamed.txt" in names, str(names))
        check("new folder populated",
              [e["name"] for e in fs.list_dir(fs.resolve("/system/app/NewFolder"))] == ["inner.bin"])
        check("grown file size", fs.stat("/system/etc/hosts")["size"] == 20 * 60)
        check("chmod applied", fs.stat("/system/etc/hosts")["mode"] & 0o7777 == 0o600,
              oct(fs.stat("/system/etc/hosts")["mode"]))


def test_indexed_directories(root):
    """A real htree directory must read, linearise and accept new entries."""
    print("indexed (htree) directories")
    mkfs, e2fsck = find_tool("mkfs.ext4"), find_tool("e2fsck")
    if not (mkfs and e2fsck):
        skip("htree", "e2fsprogs not installed")
        return
    source = os.path.join(root, "tree")
    os.makedirs(os.path.join(source, "system", "app", "Big"), exist_ok=True)
    for index in range(400):
        with open(os.path.join(source, "system", "app", "Big", f"file{index}.apk"), "w") as handle:
            handle.write("x")
    image = os.path.join(root, "htree.img")
    with open(image, "wb") as handle:
        handle.truncate(192 * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", "-d", source, image],
                   check=True, capture_output=True)
    subprocess.run([e2fsck, "-fyD", image], capture_output=True)  # builds the htree index
    with open_image(image, writable=True) as handle:
        fs = Ext4(handle, writable=True)
        base = "/system/app/Big"
        count = len(fs.list_dir(fs.resolve(base)))
        check("htree directory lists every entry", count == 400, str(count))
        fs.delete(base + "/file7.apk")
        rebuilt = fs.make_linear(base)
        check("linearise keeps entries", rebuilt == 401, str(rebuilt))
        fs.add_file(base + "/added.txt", b"hello\n")
        fs.mkdir(base + "/NewDir")
        fs.delete(base + "/file9.apk")
        handle.flush()
    clean, output = fsck_clean(e2fsck, image)
    check("e2fsck clean after htree edits", clean, output.strip().splitlines()[-1] if output else "")


def test_extra_containers(root):
    print("VDI / VHDX containers")
    mkfs = find_tool("mkfs.ext4")
    if not mkfs:
        skip("vdi/vhdx", "e2fsprogs not installed")
        return
    raw = os.path.join(root, "plain2.img")
    with open(raw, "wb") as handle:
        handle.truncate(64 * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", raw],
                   check=True, capture_output=True)

    vdi = os.path.join(root, "plain.vdi")
    build_vdi(raw, vdi)
    with open_image(vdi, writable=True) as handle:
        check("vdi detected", handle.kind == "vdi", handle.kind)
        fs = Ext4(handle, writable=True)
        fs.delete("/lost+found") if False else None
        fs.add_file("/hello.txt", b"vdi works\n")
        handle.flush()
    with open_image(vdi) as handle:
        fs = Ext4(handle)
        check("vdi write persisted", fs.read_file(fs.resolve("/hello.txt")) == b"vdi works\n")

    vhdx = os.path.join(root, "plain.vhdx")
    build_vhdx(raw, vhdx, block_size=1024 * 1024)
    with open_image(vhdx, writable=True) as handle:
        check("vhdx detected", handle.kind == "vhdx", handle.kind)
        fs = Ext4(handle, writable=True)
        fs.add_file("/hello.txt", b"vhdx works\n")
        handle.flush()
    with open_image(vhdx) as handle:
        fs = Ext4(handle)
        check("vhdx write persisted", fs.read_file(fs.resolve("/hello.txt")) == b"vhdx works\n")


def test_system_prefix(root):
    """BlueStacks nests everything under /android — the tools must find it."""
    print("nested system root (/android/system)")
    mkfs = find_tool("mkfs.ext4")
    if not mkfs:
        skip("system prefix", "e2fsprogs not installed")
        return
    source = os.path.join(root, "bsroot")
    for path in ("android/system/app/BookmarkProvider",
                 "android/system/app/PrintSpooler",
                 "android/system/priv-app/SystemUI",
                 "android/system/priv-app/com.bluestacks.settings",
                 "android/system/etc",
                 "dataFS"):
        os.makedirs(os.path.join(source, path), exist_ok=True)
    for path in ("android/system/app/BookmarkProvider/BookmarkProvider.apk",
                 "android/system/app/PrintSpooler/PrintSpooler.apk",
                 "android/system/priv-app/SystemUI/SystemUI.apk",
                 "android/system/priv-app/com.bluestacks.settings/com.bluestacks.settings.apk"):
        with open(os.path.join(source, path), "w") as handle:
            handle.write("x")
    with open(os.path.join(source, "android/system/etc/hosts"), "w") as handle:
        handle.write("127.0.0.1 localhost\n")
    image = os.path.join(root, "bs.img")
    with open(image, "wb") as handle:
        handle.truncate(128 * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", "-d", source, image],
                   check=True, capture_output=True)
    session = Session()
    session.open(image, writable=False)
    check("system root detected", session.system_prefix == "/android", repr(session.system_prefix))
    keys = [item["key"] for item in session.scan()["items"]]
    check("bloat found under the nested root",
          any(key.endswith("/BookmarkProvider") for key in keys), str(keys))
    check("core package still flagged risky",
          any(item["risk"] == "risky" for item in session.scan()["items"]))
    report = audit(session)
    check("report uses the nested root", report.get("system_root") == "/android/system",
          str(report.get("system_root")))
    session.close()


def test_audit(root):
    print("image report")
    image, _ = build_ext4_fixture(root)
    if image is None:
        skip("audit", "e2fsprogs not installed")
        return
    session = Session()
    session.open(image, writable=False)
    report = audit(session)
    text = format_report(report)
    check("report finds the system tree",
          any(item["path"] == "/system/app" for item in report["exists"]))
    check("report counts packages", report["packages"].get("/system/app", 0) >= 1,
          str(report["packages"]))
    check("report counts hosts lines", report["hosts_entries"] >= 1)
    check("report finds bloat", report["bloat_items"] >= 1, str(report["bloat_items"]))
    check("report renders", "CHANGEABLE NOW" in text and "PRESENT ON THIS IMAGE" in text)
    session.close()


def test_containers(root):
    print("containers")
    mkfs = find_tool("mkfs.ext4")
    if not mkfs:
        skip("sparse/vhd roundtrip", "e2fsprogs not installed")
        return
    raw = os.path.join(root, "plain.img")
    with open(raw, "wb") as handle:
        handle.truncate(64 * 1024 * 1024)
    subprocess.run([mkfs, "-q", "-b", "4096", "-I", "256", "-O",
                    "extent,flex_bg,dir_index,sparse_super,metadata_csum,64bit", raw],
                   check=True, capture_output=True)

    sparse = os.path.join(root, "plain.sparse.img")
    build_sparse(raw, sparse)
    with open_image(sparse) as handle:
        check("sparse detected", handle.kind == "sparse", handle.kind)
        check("sparse readable", "lost+found" in [e["name"] for e in Ext4(handle).list_dir(2)])

    vhd = os.path.join(root, "plain.vhd")
    build_dynamic_vhd(raw, vhd, block_size=4 * 1024 * 1024)
    with open_image(vhd, writable=True) as handle:
        check("vhd detected", handle.kind == "vhd", handle.kind)
        fs = Ext4(handle, writable=True)
        check("vhd readable", "lost+found" in [e["name"] for e in fs.list_dir(2)])

    disk = os.path.join(root, "disk.img")
    offset = 1024 * 1024
    with open(disk, "wb") as out, open(raw, "rb") as src:
        out.write(b"\0" * 512)
        mbr = bytearray(512)
        mbr[446 + 4] = 0x83
        struct.pack_into("<I", mbr, 446 + 8, offset // 512)
        struct.pack_into("<I", mbr, 446 + 12, (os.path.getsize(raw) // 512))
        mbr[510:512] = b"\x55\xaa"
        out.seek(0)
        out.write(mbr)
        out.seek(offset)
        shutil.copyfileobj(src, out)
    with open_image(disk) as handle:
        check("partition auto-detected", handle.kind.endswith("partition"), handle.kind)
        check("partition readable", "lost+found" in [e["name"] for e in Ext4(handle).list_dir(2)])


def build_iso(path):
    block = 2048

    def both(value):
        return struct.pack("<I", value) + struct.pack(">I", value)

    def record(name, extent, size, flags):
        body = bytearray([0, 0])
        body += both(extent) + both(size)
        body += bytes([100, 1, 1, 0, 0, 0, 0, flags, 0, 0])
        body += struct.pack("<H", 1) + struct.pack(">H", 1)
        body += bytes([len(name)]) + name
        if len(body) % 2:
            body += b"\0"
        body[0] = len(body)
        return bytes(body)

    directory = record(b"\x00", 20, block, 2) + record(b"\x01", 20, block, 2)
    directory += record(b"HELLO.TXT;1", 21, 12, 0)
    directory += record(b"DOCS", 22, block, 2)
    directory += b"\0" * (block - len(directory))
    docs = record(b"\x00", 22, block, 2) + record(b"\x01", 20, block, 2)
    docs += record(b"NOTE.TXT;1", 23, 5, 0)
    docs += b"\0" * (block - len(docs))

    pvd = bytearray(block)
    pvd[0] = 1
    pvd[1:6] = b"CD001"
    pvd[6] = 1
    pvd[40:72] = b"ARMORA SELFTEST".ljust(32)
    pvd[80:88] = both(40)
    pvd[120:132] = struct.pack("<H", 1) + struct.pack(">H", 1) + struct.pack("<H", 1) + struct.pack(">H", 1)
    pvd[128:132] = struct.pack("<H", block) + struct.pack(">H", block)
    pvd[156:190] = record(b"\x00", 20, block, 2)
    terminator = bytearray(block)
    terminator[0] = 255
    terminator[1:6] = b"CD001"
    terminator[6] = 1

    image = bytearray(b"\0" * (block * 24))
    image[16 * block:17 * block] = pvd
    image[17 * block:18 * block] = terminator
    image[20 * block:21 * block] = directory
    image[21 * block:21 * block + 12] = b"hello world\n"
    image[22 * block:23 * block] = docs
    image[23 * block:23 * block + 5] = b"note\n"
    with open(path, "wb") as handle:
        handle.write(image)


def test_iso(root):
    print("ISO9660")
    path = os.path.join(root, "test.iso")
    build_iso(path)
    with IsoImage(path) as iso:
        names = [e["name"] for e in iso.list_dir("/")]
        check("iso root listing", sorted(names) == ["DOCS", "HELLO.TXT"], str(names))
        check("iso read", iso.read_file("/HELLO.TXT") == b"hello world\n")
        check("iso nested", iso.stat("/DOCS/NOTE.TXT")["size"] == 5)


def test_cli(root):
    print("CLI")
    image, _ = build_ext4_fixture(root)
    if image is None:
        skip("cli info", "e2fsprogs not installed")
        return
    result = subprocess.run([sys.executable, "-m", "imagetool", "info", image],
                            capture_output=True, text=True,
                            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    check("imagetool info", result.returncode == 0 and "block size" in result.stdout, result.stderr[:120])


def main():
    temp = tempfile.mkdtemp(prefix="imagetool-selftest-")
    try:
        test_ext4(temp)
        test_write_ops(temp)
        test_indexed_directories(temp)
        test_system_prefix(temp)
        test_audit(temp)
        test_containers(temp)
        test_extra_containers(temp)
        test_iso(temp)
        test_cli(temp)
    finally:
        shutil.rmtree(temp, ignore_errors=True)

    print()
    if SKIPS:
        print(f"skipped: {len(SKIPS)}")
    if FAILURES:
        print(f"FAILED: {len(FAILURES)}")
        for item in FAILURES:
            print("  - " + item)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
