"""VirtualBox VDI images (BlueStacks 4 used these; VirtualBox still does).

Layout: a 512-byte header, an array of 32-bit block offsets, then the blocks.
The reader and writer here handle both dynamic (sparse) and fixed images.
"""

import os
import struct

from .crc32c import crc32c  # noqa: F401  (kept for symmetry with the other containers)

VDI_MAGIC = 0xBEDA107F


class VdiError(Exception):
    pass


class VdiImage:
    kind = "vdi"

    def __init__(self, path: str, writable: bool = False):
        self.path = path
        self.writable = writable
        self._file = open(path, "r+b" if writable else "rb")
        head = self._file.read(512)
        if len(head) < 512:
            raise VdiError("file is too small to be a VDI image")
        self._magic, = struct.unpack_from("<I", head, 0x00)
        if self._magic != VDI_MAGIC:
            raise VdiError("not a VDI image (bad magic)")
        self.version, = struct.unpack_from("<I", head, 0x04)
        self.image_type, = struct.unpack_from("<I", head, 0x0C)   # 1 dynamic, 2 fixed
        self.bat_offset, = struct.unpack_from("<I", head, 0x24)
        self.data_offset, = struct.unpack_from("<I", head, 0x28)
        self.sector_size, = struct.unpack_from("<I", head, 0x38)
        self.size, = struct.unpack_from("<Q", head, 0x40)
        self.block_size, = struct.unpack_from("<I", head, 0x48)
        self.extra_per_block, = struct.unpack_from("<I", head, 0x4C)
        self.block_count, = struct.unpack_from("<I", head, 0x50)
        if not self.block_size:
            self.block_size = 1024 * 1024
        self._load_bat()

    def _load_bat(self):
        self._file.seek(self.bat_offset)
        raw = self._file.read(self.block_count * 4)
        self._bat = list(struct.unpack("<" + "I" * self.block_count, raw[:self.block_count * 4]))
        if self.image_type == 2:
            # Fixed images keep their payload contiguously from the data offset.
            self._bat = [0xFFFFFFFF] * self.block_count
        self._stride = self.block_size + self.extra_per_block

    def _block_file_offset(self, index: int):
        entry = self._bat[index]
        if entry == 0xFFFFFFFF:
            return None
        if self.image_type == 2:
            return self.data_offset + index * self._stride
        return entry * 512

    # ------------------------------------------------------------------- io

    def read(self, offset: int, length: int) -> bytes:
        if offset >= self.size:
            return b""
        length = min(length, self.size - offset)
        out = bytearray()
        remaining = length
        position = offset
        while remaining > 0:
            index = position // self.block_size
            within = position % self.block_size
            take = min(self.block_size - within, remaining)
            file_offset = self._block_file_offset(index)
            if file_offset is None:
                out.extend(b"\0" * take)
            else:
                self._file.seek(file_offset + within)
                chunk = self._file.read(take)
                out.extend(chunk.ljust(take, b"\0"))
            position += take
            remaining -= take
        return bytes(out)

    def write(self, offset: int, data: bytes) -> None:
        if not self.writable:
            raise VdiError("this VDI was opened read-only")
        if offset + len(data) > self.size:
            raise VdiError("write past the end of the virtual disk")
        remaining = len(data)
        position = offset
        done = 0
        while remaining > 0:
            index = position // self.block_size
            within = position % self.block_size
            take = min(self.block_size - within, remaining)
            file_offset = self._block_file_offset(index)
            if file_offset is None:
                file_offset = self._allocate_block(index)
            self._file.seek(file_offset + within)
            self._file.write(data[done:done + take])
            position += take
            remaining -= take
            done += take

    def _allocate_block(self, index: int) -> int:
        self._file.seek(0, os.SEEK_END)
        end = self._file.tell()
        end = (end + 511) // 512 * 512
        self._file.seek(end)
        self._file.write(b"\0" * self.block_size)
        self._bat[index] = end // 512
        self._file.seek(self.bat_offset + index * 4)
        self._file.write(struct.pack("<I", end // 512))
        return end

    def flush(self) -> None:
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
