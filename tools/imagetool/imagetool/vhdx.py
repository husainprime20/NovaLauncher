"""Microsoft VHDX (Hyper-V, Windows sandbox images, newer BlueStacks builds).

Reading is complete (4 KB headers, region table, metadata, BAT). Writing covers the
case the tool needs: modifying blocks that already have payload, and allocating new
payload blocks for blocks that are still sparse.
"""

import os
import struct

from .crc32c import crc32c

VHDX_MAGIC = b"vhdxfile"


def _guid(data1, data2, data3, tail):
    return struct.pack("<IHH", data1, data2, data3) + bytes(tail)


BAT_GUID = _guid(0x2DC27766, 0xF623, 0x4200, [0x9D, 0x64, 0x11, 0x5E, 0x9B, 0xFD, 0x4A, 0x08])
METADATA_GUID = _guid(0x8B7CA206, 0x4790, 0x4B9A, [0xB8, 0xFE, 0x57, 0x5F, 0x05, 0x0F, 0x88, 0x6E])

FILE_PARAMS_GUID = _guid(0xCAA16737, 0xFA36, 0x4D43, [0xB3, 0xB6, 0x33, 0xF0, 0xAA, 0x44, 0xE7, 0x6B])
VIRTUAL_SIZE_GUID = _guid(0x2FA54224, 0xCD1B, 0x4876, [0xB2, 0x11, 0x5D, 0xBE, 0xD8, 0x3B, 0xF4, 0xB8])
PAGE83_GUID = _guid(0xBECA12AB, 0xB2E6, 0x4523, [0x93, 0xEF, 0xC3, 0x09, 0xE0, 0x00, 0xC7, 0x46])
LOGICAL_SECTOR_GUID = _guid(0x8141BF1D, 0xA96F, 0x4709, [0xBA, 0x47, 0xF2, 0x33, 0xA8, 0xFA, 0xAB, 0x5F])
PHYSICAL_SECTOR_GUID = _guid(0xCDA348C7, 0x445D, 0x4471, [0x9C, 0xC9, 0xE9, 0x88, 0x52, 0x51, 0xC5, 0x56])
PARENT_LOCATOR_GUID = _guid(0xA8D35F2D, 0xB30B, 0x454D, [0xAB, 0xF7, 0xD3, 0xD8, 0x48, 0x34, 0xAB, 0x0C])

BLOCK_NOT_PRESENT = 0
BLOCK_UNDEFINED = 1
BLOCK_ZERO = 2
BLOCK_UNMAPPED = 3
BLOCK_FULLY_PRESENT = 6
BLOCK_PARTIALLY_PRESENT = 7


class VhdxError(Exception):
    pass


def _read_guids(grid):
    return grid


class VhdxImage:
    kind = "vhdx"

    def __init__(self, path: str, writable: bool = False):
        self.path = path
        self.writable = writable
        self._file = open(path, "r+b" if writable else "rb")
        if self._file.read(8) != VHDX_MAGIC:
            raise VhdxError("not a VHDX image")
        self._header = self._pick_header()
        self._regions = self._read_regions()
        bat = self._regions.get("bat")
        metadata = self._regions.get("metadata")
        if not bat or not metadata:
            raise VhdxError("VHDX is missing its BAT or metadata region")
        self._bat_offset = bat[0]
        self._bat_length = bat[1]
        self._meta_offset = metadata[0]
        self._meta_length = metadata[1]
        self._metadata = self._read_metadata()
        self.size = self._metadata.get("virtual_size", 0)
        self.block_size = self._metadata.get("block_size", 2 * 1024 * 1024)
        self.sector_size = self._metadata.get("sector_size", 512)
        self.has_parent = "parent" in self._metadata
        self._entries = (self.size + self.block_size - 1) // self.block_size
        if self.has_parent:
            raise VhdxError("differencing VHDX (with a parent disk) is not supported")
        if self._entries * 8 > self._bat_length:
            raise VhdxError("VHDX BAT is smaller than the disk needs")
        self.log_guid = self._header.get("log_guid", b"\0" * 16)

    # --------------------------------------------------------------- headers

    def _pick_header(self):
        best = None
        for offset in (64 * 1024, 128 * 1024):
            self._file.seek(offset)
            raw = self._file.read(4096)
            if len(raw) < 4096 or raw[:4] != b"head":
                continue
            stored, = struct.unpack_from("<I", raw, 4)
            work = bytearray(raw)
            struct.pack_into("<I", work, 4, 0)
            if crc32c(0xFFFFFFFF, bytes(work)) != stored:
                continue
            sequence, = struct.unpack_from("<Q", raw, 8)
            info = {
                "sequence": sequence,
                "log_guid": raw[48:64],
                "log_version": struct.unpack_from("<H", raw, 64)[0],
                "version": struct.unpack_from("<H", raw, 66)[0],
                "log_length": struct.unpack_from("<I", raw, 68)[0],
                "log_offset": struct.unpack_from("<Q", raw, 72)[0],
            }
            if best is None or info["sequence"] > best["sequence"]:
                best = info
        if best is None:
            raise VhdxError("VHDX headers are missing or corrupt")
        return best

    def _read_regions(self):
        for offset in (192 * 1024, 256 * 1024):
            self._file.seek(offset)
            raw = self._file.read(64 * 1024)
            if len(raw) < 64 or raw[:4] != b"regi":
                continue
            stored, = struct.unpack_from("<I", raw, 4)
            work = bytearray(raw)
            struct.pack_into("<I", work, 4, 0)
            if crc32c(0xFFFFFFFF, bytes(work)) != stored:
                continue
            count, = struct.unpack_from("<I", raw, 8)
            regions = {}
            for index in range(min(count, 2047)):
                base = 16 + index * 32
                guid = raw[base:base + 16]
                file_offset, length, required = struct.unpack_from("<QII", raw, base + 16)
                if guid == BAT_GUID:
                    regions["bat"] = (file_offset * 1024 * 1024, length * 1024 * 1024)
                elif guid == METADATA_GUID:
                    regions["metadata"] = (file_offset * 1024 * 1024, length * 1024 * 1024)
                elif guid == bytes.fromhex("57d2b1c1d9c24e4c8b9e9e0f0e0d0c0b".ljust(32, "0")[:32]):
                    regions["unknown"] = (file_offset, length)
            if regions:
                return regions
        raise VhdxError("VHDX region table is missing or corrupt")

    def _read_metadata(self):
        self._file.seek(self._meta_offset)
        raw = self._file.read(min(self._meta_length, 1024 * 1024))
        if raw[:8] != b"metadata":
            raise VhdxError("VHDX metadata table is corrupt")
        count, = struct.unpack_from("<H", raw, 10)
        out = {}
        for index in range(min(count, 64)):
            base = 32 + index * 32
            guid = raw[base:base + 16]
            offset, length, _flags = struct.unpack_from("<III", raw, base + 16)
            payload = raw[offset:offset + length]
            if guid == FILE_PARAMS_GUID and len(payload) >= 8:
                out["block_size"] = struct.unpack_from("<I", payload, 0)[0]
            elif guid == VIRTUAL_SIZE_GUID and len(payload) >= 8:
                out["virtual_size"] = struct.unpack_from("<Q", payload, 0)[0]
            elif guid == LOGICAL_SECTOR_GUID and len(payload) >= 4:
                out["sector_size"] = struct.unpack_from("<I", payload, 0)[0]
            elif guid == PHYSICAL_SECTOR_GUID and len(payload) >= 4:
                out["physical_sector_size"] = struct.unpack_from("<I", payload, 0)[0]
            elif guid == PAGE83_GUID:
                out["disk_id"] = payload
            elif guid == PARENT_LOCATOR_GUID and length:
                out["parent"] = payload
        return out

    # ------------------------------------------------------------------- bat

    def _entry(self, index: int):
        self._file.seek(self._bat_offset + index * 8)
        raw = self._file.read(8)
        if len(raw) < 8:
            return BLOCK_NOT_PRESENT, 0
        value, = struct.unpack("<Q", raw)
        state = value & 0x7
        offset = (value >> 20) & 0xFFFFFFFFFF
        return state, offset * 1024 * 1024

    def _set_entry(self, index: int, state: int, offset: int):
        value = ((offset // (1024 * 1024)) << 20) | state
        self._file.seek(self._bat_offset + index * 8)
        self._file.write(struct.pack("<Q", value))

    # -------------------------------------------------------------------- io

    def read(self, offset: int, length: int) -> bytes:
        if offset >= self.size:
            return b""
        length = min(length, self.size - offset)
        out = bytearray()
        position, remaining = offset, length
        while remaining > 0:
            index = position // self.block_size
            within = position % self.block_size
            take = min(self.block_size - within, remaining)
            state, file_offset = self._entry(index)
            if state in (BLOCK_FULLY_PRESENT, BLOCK_PARTIALLY_PRESENT) and file_offset:
                self._file.seek(file_offset + within)
                out.extend(self._file.read(take).ljust(take, b"\0"))
            else:
                out.extend(b"\0" * take)
            position += take
            remaining -= take
        return bytes(out)

    def write(self, offset: int, data: bytes) -> None:
        if not self.writable:
            raise VhdxError("this VHDX was opened read-only")
        if offset + len(data) > self.size:
            raise VhdxError("write past the end of the virtual disk")
        position, remaining, done = offset, len(data), 0
        while remaining > 0:
            index = position // self.block_size
            within = position % self.block_size
            take = min(self.block_size - within, remaining)
            state, file_offset = self._entry(index)
            if state not in (BLOCK_FULLY_PRESENT, BLOCK_PARTIALLY_PRESENT) or not file_offset:
                file_offset = self._allocate(index)
            self._file.seek(file_offset + within)
            self._file.write(data[done:done + take])
            position += take
            remaining -= take
            done += take

    def _allocate(self, index: int) -> int:
        self._file.seek(0, os.SEEK_END)
        end = self._file.tell()
        end = (end + 1024 * 1024 - 1) // (1024 * 1024) * (1024 * 1024)
        self._file.seek(end)
        self._file.write(b"\0" * self.block_size)
        self._set_entry(index, BLOCK_FULLY_PRESENT, end)
        return end

    def flush(self) -> None:
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
