"""Minimal ISO9660 + Joliet reader — enough to browse and extract from an ISO."""

import struct


class IsoError(Exception):
    pass


class IsoImage:
    kind = "iso9660"

    def __init__(self, path):
        self.path = path
        self._file = open(path, "rb")
        self._file.seek(0, 2)
        self.size = self._file.tell()
        self.joliet = False
        self._root = None
        self._block = 2048
        self._read_descriptors()
        if self._root is None:
            raise IsoError("no ISO9660 primary volume descriptor found")

    # ------------------------------------------------------------------ setup

    def _read_descriptors(self):
        primary = None
        supplementary = None
        for index in range(16, 64):
            self._file.seek(index * 2048)
            header = self._file.read(2048)
            if len(header) < 2048 or header[1:6] != b"CD001":
                break
            kind = header[0]
            if kind == 1:
                primary = header
            elif kind == 2 and header[88:91] in (b"%/@", b"%/C", b"%/E"):
                supplementary = header
            elif kind == 255:
                break
        chosen = supplementary or primary
        if chosen is None:
            return
        self.joliet = chosen is supplementary
        self._block = struct.unpack_from("<H", chosen, 128)[0] or 2048
        self.volume_id = self._text(chosen[40:72])
        length = struct.unpack_from("<I", chosen, 80)[0] * self._block
        self.size = min(self.size, length) if length else self.size
        self._root = self._parse_record(chosen[156:190])
        if self._root is not None:
            self._root["type"] = "dir"
            self._root["name"] = "/"
            self._root["flags"] = 2

    @staticmethod
    def _text(raw: bytes) -> str:
        return raw.decode("utf-8", "replace").strip()

    def _parse_record(self, record: bytes):
        if len(record) < 34 or record[0] == 0:
            return None
        extent = struct.unpack_from("<I", record, 2)[0]
        size = struct.unpack_from("<I", record, 10)[0]
        flags = record[25]
        name_len = record[32]
        name = record[33:33 + name_len]
        return {"extent": extent, "size": size, "flags": flags, "name": name}

    def _decode_name(self, raw: bytes) -> str:
        if raw in (b"\x00", b"\x01"):
            return "." if raw == b"\x00" else ".."
        if self.joliet:
            text = raw.decode("utf-16-be", "replace")
        else:
            text = raw.decode("latin-1")
        if ";" in text:
            text = text.split(";")[0]
        return text.replace("\\", "/")

    # ------------------------------------------------------------- navigation

    def _children(self, directory):
        data = self._read_extent(directory["extent"], directory["size"])
        offset = 0
        out = []
        while offset < len(data):
            length = data[offset]
            if length == 0:
                offset = (offset // self._block + 1) * self._block
                continue
            record = self._parse_record(data[offset:offset + length])
            offset += length
            if record is None:
                continue
            name = self._decode_name(record["name"])
            if name in (".", ".."):
                continue
            record["name"] = name
            record["type"] = "dir" if record["flags"] & 0x02 else "file"
            out.append(record)
        return out

    def resolve(self, path: str):
        parts = [p for p in path.split("/") if p and p != "."]
        node = self._root
        for part in parts:
            if part == "..":
                continue
            match = None
            for child in self._children(node):
                if child["name"].lower() == part.lower():
                    match = child
                    break
            if match is None:
                return None
            node = match
        return node

    def list_dir(self, path: str):
        node = self.resolve(path)
        if node is None:
            raise IsoError(f"not found: {path}")
        if node["type"] != "dir":
            raise IsoError("not a directory")
        return [{"name": c["name"], "ino": c["extent"],
                 "type": c["type"]} for c in self._children(node)]

    def stat(self, path: str):
        node = self.resolve(path)
        if node is None:
            raise IsoError(f"not found: {path}")
        return {"type": node["type"], "size": node["size"]}

    def read_file(self, path: str, limit=None):
        node = self.resolve(path) if isinstance(path, str) else path
        if node is None:
            raise IsoError("not found")
        if node["type"] == "dir":
            raise IsoError("cannot read a directory")
        return self._read_extent(node["extent"], node["size"], limit)

    def _read_extent(self, extent, size, limit=None):
        length = size if limit is None else min(size, limit)
        self._file.seek(extent * self._block)
        return self._file.read(length)

    def close(self):
        try:
            self._file.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def looks_like_iso(path: str) -> bool:
    try:
        with open(path, "rb") as handle:
            handle.seek(0x8001)
            return handle.read(5) == b"CD001"
    except Exception:
        return False
