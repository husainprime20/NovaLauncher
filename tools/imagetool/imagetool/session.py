"""One open image: container + ext4 + the bookkeeping the UI needs."""

import os
import shutil
import time

from .container import (ImageError, build_dynamic_vhd, build_sparse, build_vdi,
                        build_vhdx, open_image)
from .ext4 import Ext4, Ext4Error
from .iso9660 import IsoError, IsoImage, looks_like_iso
from . import debloat


class Session:
    def __init__(self):
        self.path = None
        self.image = None
        self.fs = None
        self.writable = False
        self.allow_write = False
        self.backup_path = None
        self.log = []

    # ------------------------------------------------------------------ open

    def open(self, path: str, writable: bool = True):
        self.close()
        if not os.path.exists(path):
            raise ImageError(f"file not found: {path}")
        self.path = os.path.abspath(path)
        self.allow_write = writable
        self.iso = None
        self.system_prefix = ""
        if looks_like_iso(self.path):
            # ISO9660 is browsable and extractable, never writable.
            self.iso = IsoImage(self.path)
            self.image = None
            self.fs = None
            self.writable = False
            self.backup_path = None
            self.log = []
            self.note(f"Opened {os.path.basename(self.path)} (ISO9660)")
            return self.state()
        self.image = open_image(self.path, writable=writable)
        self.fs = Ext4(self.image, writable=writable)
        self.system_prefix = debloat.detect_system_prefix(self.fs)
        self.writable = writable
        self.backup_path = None
        self.log = []
        self.note(f"Opened {os.path.basename(self.path)}")
        return self.state()

    def close(self):
        if self.image is not None:
            try:
                self.image.close()
            except Exception:
                pass
        if getattr(self, "iso", None) is not None:
            try:
                self.iso.close()
            except Exception:
                pass
        self.iso = None
        self.image = None
        self.fs = None
        self.path = None

    def require_fs(self):
        if self.fs is None:
            raise Ext4Error("no image is open")
        return self.fs

    # -------------------------------------------------------------- helpers

    def note(self, message: str):
        self.log.append({"at": int(time.time()), "message": message})
        self.log = self.log[-60:]

    def state(self):
        if self.iso is not None:
            return {
                "opened": True,
                "path": self.path,
                "name": os.path.basename(self.path),
                "container": "iso9660",
                "writable": False,
                "backup": None,
                "log": self.log,
                "stats": {
                    "total_bytes": self.iso.size,
                    "free_bytes": 0,
                    "used_bytes": self.iso.size,
                    "inodes": 0,
                    "free_inodes": 0,
                    "block_size": self.iso._block,
                    "label": getattr(self.iso, "volume_id", ""),
                    "features": ["iso9660", "joliet" if self.iso.joliet else "primary"],
                },
            }
        if self.fs is None:
            return {"opened": False, "writable": self.allow_write, "log": self.log}
        stats = self.fs.stats()
        return {
            "opened": True,
            "path": self.path,
            "name": os.path.basename(self.path),
            "container": self.image.kind,
            "writable": self.allow_write,
            "backup": self.backup_path,
            "log": self.log,
            "stats": {
                **stats.as_dict(),
                "features": stats.features,
            },
        }

    def backup(self):
        if not self.path:
            raise ImageError("no image is open")
        if self.backup_path and os.path.exists(self.backup_path):
            return self.backup_path
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = f"{self.path}.bak-{stamp}"
        shutil.copy2(self.path, target)
        self.backup_path = target
        self.note(f"Backup written: {os.path.basename(target)}")
        return target

    # ------------------------------------------------------------ navigation

    def list_dir(self, path: str, with_sizes: bool = False):
        """Fast directory listing.

        Sizes come straight from the inode that the directory entry points at, so a
        listing costs one inode read per entry — no path re-resolution and, by
        default, no recursive walking. Recursive folder sizes are opt-in
        (`with_sizes=True`) because they are expensive on a real system image.
        """
        if self.iso is not None:
            entries = []
            for entry in self.iso.list_dir(path):
                child = path.rstrip("/") + "/" + entry["name"]
                size = 0
                if entry["type"] == "file":
                    try:
                        size = self.iso.stat(child)["size"]
                    except Exception:
                        size = 0
                entries.append({"name": entry["name"], "path": child, "type": entry["type"],
                                "size": size, "mode": None, "ino": entry["ino"]})
            entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
            return entries

        fs = self.require_fs()
        ino = fs.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        children = fs.list_dir(ino)
        size_cache = {}
        entries = []
        base = path.rstrip("/")
        for entry in children:
            child = base + "/" + entry["name"]
            size = 0
            mode = None
            try:
                inode = fs.read_inode(entry["ino"])
                mode = fs.inode_mode(inode)
                if entry["type"] != "dir":
                    size = fs.inode_size_bytes(inode)
            except Exception:
                pass
            if entry["type"] == "dir" and with_sizes:
                size = debloat._dir_size(fs, child)
            entries.append({
                "name": entry["name"],
                "path": child,
                "type": entry["type"],
                "size": size,
                "mode": mode,
                "ino": entry["ino"],
            })
        entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
        return entries

    def folder_size(self, path: str) -> int:
        """Recursive size of one folder — run this off the UI thread."""
        if self.iso is not None:
            return 0
        return debloat._dir_size(self.require_fs(), path)

    def read_text(self, path: str, limit: int = 200_000):
        if self.iso is not None:
            info = self.iso.stat(path)
            data = self.iso.read_file(path, limit=limit)
            text = None
            if b"\0" not in data[:4096]:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = data.decode("latin-1")
            return {"path": path, "size": info["size"], "capacity": 0,
                    "text": text, "truncated": info["size"] > limit}
        fs = self.require_fs()
        ino = fs.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        info = fs.stat(path)
        if info["type"] != "file":
            raise Ext4Error("not a regular file")
        data = fs.read_file(ino, limit=limit)
        text = None
        if b"\0" not in data[:4096]:
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("latin-1")
        capacity = 0
        try:
            capacity = fs.capacity(path)
        except Exception:
            pass
        return {"path": path, "size": info["size"], "capacity": capacity,
                "text": text, "truncated": info["size"] > limit}

    # -------------------------------------------------------------- debloat

    def scan(self):
        if self.iso is not None:
            return {"categories": {}, "items": [], "total": 0}
        fs = self.require_fs()
        candidates = debloat.scan(fs, self.system_prefix)
        return {
            "categories": debloat.CATEGORIES,
            "items": [c.as_dict() for c in candidates],
            "total": sum(c.size for c in candidates if c.risk != debloat.RISK_RISKY),
        }

    def apply(self, paths, make_backup: bool = True):
        if not self.allow_write:
            raise Ext4Error("this session is read-only — restart the tool with --write")
        fs = self.require_fs()
        if make_backup and not self.backup_path:
            self.backup()
        freed_inodes = 0
        freed_bytes = 0
        removed = []
        errors = []
        for path in paths:
            if path in ("/", ""):
                continue
            try:
                size = debloat._dir_size(fs, path)
                count = fs.delete(path)
                freed_inodes += count
                freed_bytes += size
                removed.append(path)
                self.note(f"Removed {path}")
            except Exception as exc:
                errors.append(f"{path}: {exc}")
                self.note(f"FAILED {path}: {exc}")
        if removed:
            self.image.flush()
        return {
            "removed": removed,
            "errors": errors,
            "freed_inodes": freed_inodes,
            "freed_bytes": freed_bytes,
            "state": self.state(),
        }

    def write_text(self, path: str, content: str):
        if not self.allow_write:
            raise Ext4Error("this session is read-only — restart the tool with --write")
        fs = self.require_fs()
        if not self.backup_path:
            self.backup()
        data = content.encode("utf-8")
        capacity = 0
        try:
            capacity = fs.capacity(path)
        except Exception:
            capacity = 0
        if len(data) > capacity:
            # The edit does not fit the blocks the file already owns: allocate new ones.
            fs.replace_file(path, data)
            self.note(f"Rewrote {path} (grew to {len(data)} bytes)")
        else:
            fs.write_file_inplace(path, data)
            self.note(f"Rewrote {path}")
        self.image.flush()
        return self.state()

    def chmod(self, path: str, mode: int):
        fs = self._guard()
        result = fs.chmod(path, mode)
        self.image.flush()
        self.note(f"chmod {oct(mode)} {path}")
        return result

    # ---------------------------------------------------------- add / replace

    def _guard(self):
        if not self.allow_write:
            raise Ext4Error("read-only session — start the tool with write access")
        if self.iso is not None:
            raise Ext4Error("ISO images are read-only")
        return self.require_fs()

    def add_local_file(self, image_path: str, local_file: str, mode: int = 0o644):
        fs = self._guard()
        with open(local_file, "rb") as handle:
            data = handle.read()
        if not self.backup_path:
            self.backup()
        ino = fs.add_file(image_path, data, mode=mode)
        self.image.flush()
        self.note(f"Added {image_path} ({len(data)} bytes)")
        return ino

    def add_bytes(self, image_path: str, data: bytes, mode: int = 0o644):
        fs = self._guard()
        if not self.backup_path:
            self.backup()
        ino = fs.add_file(image_path, data, mode=mode)
        self.image.flush()
        self.note(f"Added {image_path} ({len(data)} bytes)")
        return ino

    def replace_with_local_file(self, image_path: str, local_file: str):
        fs = self._guard()
        with open(local_file, "rb") as handle:
            data = handle.read()
        if not self.backup_path:
            self.backup()
        ino = fs.replace_file(image_path, data)
        self.image.flush()
        self.note(f"Replaced {image_path} ({len(data)} bytes)")
        return ino

    def make_dir(self, image_path: str):
        fs = self._guard()
        if not self.backup_path:
            self.backup()
        ino = fs.mkdir(image_path)
        self.image.flush()
        self.note(f"Created folder {image_path}")
        return ino

    def rename(self, image_path: str, new_name: str):
        fs = self._guard()
        if not self.backup_path:
            self.backup()
        ino = fs.rename(image_path, new_name)
        self.image.flush()
        self.note(f"Renamed {image_path} -> {new_name}")
        return ino

    def simplify_index(self, image_path: str):
        fs = self._guard()
        if not self.backup_path:
            self.backup()
        count = fs.make_linear(image_path)
        self.image.flush()
        self.note(f"Simplified index of {image_path} ({count} entries)")
        return count

    def extract(self, image_path: str, local_file: str):
        fs = self.require_fs()
        if self.iso is not None:
            data = self.iso.read_file(image_path)
        else:
            ino = fs.resolve(image_path)
            if ino is None:
                raise Ext4Error(f"not found: {image_path}")
            data = fs.read_file(ino)
        with open(local_file, "wb") as handle:
            handle.write(data)
        self.note(f"Extracted {image_path} -> {os.path.basename(local_file)}")
        return len(data)

    def export_sparse(self):
        if not self.path:
            raise ImageError("no image is open")
        target = self.path + ".sparse.img"
        build_sparse(self.path, target)
        self.note(f"Exported {os.path.basename(target)}")
        return target

    def export(self, fmt: str):
        """Converts the current image to another container format."""
        if not self.path:
            raise ImageError("no image is open")
        if self.backup_path:
            self.image.flush()
        original = self.path
        tmp = None
        source = original
        if not original.lower().endswith((".img", ".raw", ".bin")):
            # The converters want a flat raw file; unwrap through a temp copy.
            tmp = original + ".raw.tmp"
            with open(tmp, "wb") as out:
                remaining = self.image.size
                position = 0
                while remaining > 0:
                    chunk = self.image.read(position, min(8 * 1024 * 1024, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    position += len(chunk)
                    remaining -= len(chunk)
            source = tmp
        try:
            if fmt == "sparse":
                target = original + ".sparse.img"
                build_sparse(source, target)
            elif fmt == "vhdx":
                target = original + ".vhdx"
                build_vhdx(source, target)
            elif fmt == "vdi":
                target = original + ".vdi"
                build_vdi(source, target)
            elif fmt == "vhd":
                target = original + ".vhd"
                build_dynamic_vhd(source, target)
            elif fmt == "raw":
                target = original + ".raw.img"
                if source != target:
                    shutil.copy2(source, target)
            else:
                raise ImageError(f"unknown format: {fmt}")
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        self.note(f"Exported {os.path.basename(target)} ({fmt})")
        return target
