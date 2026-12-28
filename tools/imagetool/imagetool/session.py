"""One open image: container + ext4 + the bookkeeping the UI needs."""

import os
import shutil
import time

from .container import ImageError, build_sparse, open_image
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

    def list_dir(self, path: str):
        if self.iso is not None:
            entries = []
            for entry in self.iso.list_dir(path):
                child = path.rstrip("/") + "/" + entry["name"]
                try:
                    size = self.iso.stat(child)["size"]
                except Exception:
                    size = 0
                entries.append({"name": entry["name"], "path": child, "type": entry["type"],
                                "size": size if entry["type"] == "file" else 0,
                                "ino": entry["ino"]})
            entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
            return entries
        fs = self.require_fs()
        ino = fs.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        entries = []
        for entry in fs.list_dir(ino):
            child = path.rstrip("/") + "/" + entry["name"]
            size = 0
            if entry["type"] == "dir":
                size = debloat._dir_size(fs, child)
            else:
                try:
                    size = fs.stat(child)["size"]
                except Exception:
                    size = 0
            entries.append({
                "name": entry["name"],
                "path": child,
                "type": entry["type"],
                "size": size,
                "ino": entry["ino"],
            })
        entries.sort(key=lambda e: (e["type"] != "dir", e["name"].lower()))
        return entries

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
        candidates = debloat.scan(fs)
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
        fs.write_file_inplace(path, content.encode("utf-8"))
        self.image.flush()
        self.note(f"Rewrote {path}")
        return self.state()

    def export_sparse(self):
        if not self.path:
            raise ImageError("no image is open")
        target = self.path + ".sparse.img"
        build_sparse(self.path, target)
        self.note(f"Exported {os.path.basename(target)}")
        return target
