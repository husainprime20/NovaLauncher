"""Container formats: raw ext4 images, Android sparse images, VHD disks.

Everything above this layer sees one interface — ``read(offset, length)`` and
``write(offset, data)`` over a flat byte address space — so the ext4 code does not
care whether the bytes came from a plain .img, a sparse .img or a VHD.
"""

import os
import struct

SPARSE_MAGIC = 0xED26FF3A
CHUNK_RAW = 0xCAC1
CHUNK_FILL = 0xCAC2
CHUNK_DONT_CARE = 0xCAC3
CHUNK_CRC32 = 0xCAC4

VHD_COOKIE = b"conectix"
VHDX_COOKIE = b"vhdxfile"


class ImageError(Exception):
    pass


class Image:
    """Flat view of a disk image."""

    size = 0
    kind = "raw"

    def read(self, offset: int, length: int) -> bytes:
        raise NotImplementedError

    def write(self, offset: int, data: bytes) -> None:
        raise NotImplementedError

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class RawImage(Image):
    kind = "raw"

    def __init__(self, path: str, writable: bool = False):
        self.path = path
        self._file = open(path, "r+b" if writable else "rb")
        self.size = os.fstat(self._file.fileno()).st_size

    def read(self, offset, length):
        if offset >= self.size:
            return b"\0" * length
        self._file.seek(offset)
        data = self._file.read(length)
        if len(data) < length:
            data += b"\0" * (length - len(data))
        return data

    def write(self, offset, data):
        self._file.seek(offset)
        self._file.write(data)

    def flush(self):
        self._file.flush()
        os.fsync(self._file.fileno())

    def close(self):
        self._file.close()


class SparseImage(Image):
    """Android sparse image, read-only at the chunk level.

    A sparse file stores only the chunks the build system cared about, so writing
    means patching a RAW chunk in place; FILL / DONT_CARE regions are reported as
    unsupported instead of silently corrupting the image.
    """

    kind = "sparse"

    def __init__(self, path: str, writable: bool = False):
        self.path = path
        self._file = open(path, "r+b" if writable else "rb")
        header = self._file.read(28)
        magic, major, _minor, _fhdr, _chdr, blk_sz, total_blks, total_chunks, _csum = \
            struct.unpack("<IHHHHIIII", header)
        if magic != SPARSE_MAGIC:
            raise ImageError("not an Android sparse image")
        if major != 1:
            raise ImageError(f"unsupported sparse major version {major}")
        self.block_size = blk_sz
        self.size = total_blks * blk_sz
        self._chunks = []
        offset = self._file.seek(0, os.SEEK_END)
        self._file.seek(28)
        out = 0
        for _ in range(total_chunks):
            chunk_header = self._file.read(12)
            if len(chunk_header) < 12:
                raise ImageError("truncated sparse chunk header")
            ctype, _reserved, chunk_blocks, total_sz = struct.unpack("<HHII", chunk_header)
            data_off = self._file.tell()
            payload = max(0, total_sz - 12)
            out_size = chunk_blocks * blk_sz
            self._chunks.append((out, out_size, ctype, data_off, payload))
            self._file.seek(payload, os.SEEK_CUR)
            out += out_size
        self._end = offset

    def _locate(self, offset: int):
        # Chunks are ordered, so a linear scan with a cached cursor is enough in
        # practice; binary search keeps huge images quick.
        low, high = 0, len(self._chunks) - 1
        best = None
        while low <= high:
            mid = (low + high) // 2
            start, size, ctype, data_off, payload = self._chunks[mid]
            if offset < start:
                high = mid - 1
            elif offset >= start + size:
                low = mid + 1
            else:
                best = self._chunks[mid]
                break
        if best is None:
            raise ImageError(f"offset {offset} outside sparse image")
        return best

    def read(self, offset, length):
        out = bytearray()
        while length > 0:
            start, size, ctype, data_off, payload = self._locate(offset)
            within = offset - start
            take = min(length, size - within)
            if ctype == CHUNK_RAW:
                self._file.seek(data_off + within)
                out += self._file.read(take)
            elif ctype == CHUNK_FILL:
                self._file.seek(data_off)
                fill = self._file.read(4)
                out += fill * ((take + 3) // 4)
                del out[len(out) - (((take + 3) // 4) * 4 - take):]
            elif ctype in (CHUNK_DONT_CARE, CHUNK_CRC32):
                out += b"\0" * take
            else:
                raise ImageError(f"unknown sparse chunk type 0x{ctype:04X}")
            offset += take
            length -= take
        return bytes(out)

    def write(self, offset, data):
        raise ImageError(
            "writing into an Android sparse image is not supported — "
            "export it to a raw .img first"
        )

    def close(self):
        self._file.close()


class VhdImage(Image):
    """VHD (fixed and dynamic), patched in place.

    Dynamic VHDs keep data in 2 MiB blocks with a sector bitmap at the start of
    each block; one entry of the BAT points at each block. Reading and writing are
    simple address translation, so no rewriting of the container is needed.
    """

    kind = "vhd"

    def __init__(self, path: str, writable: bool = False):
        self.path = path
        self._file = open(path, "r+b" if writable else "rb")
        self._file.seek(0, os.SEEK_END)
        file_size = self._file.tell()
        self._file.seek(file_size - 512)
        footer = self._file.read(512)
        if len(footer) < 512 or footer[:8] != VHD_COOKIE:
            raise ImageError("not a VHD image (no connectix footer)")
        data_offset, = struct.unpack(">Q", footer[16:24])
        self.size, = struct.unpack(">Q", footer[48:56])
        self.disk_type, = struct.unpack(">I", footer[60:64])
        self.block_size = 0
        self._bitmap_bytes = 512
        self._bat = []
        self._data_offset = data_offset

        if self.disk_type == 2:          # fixed disk: payload starts at 0
            self._payload_start = 0
        elif self.disk_type == 3:        # dynamic disk
            self._file.seek(data_offset)
            dyn = self._file.read(1024)
            if dyn[:8] != b"cxsparse":
                raise ImageError("dynamic VHD header missing")
            table_offset, = struct.unpack(">Q", dyn[16:24])
            max_entries, block_size = struct.unpack(">II", dyn[28:36])
            self.block_size = block_size
            self._file.seek(table_offset)
            raw = self._file.read(max_entries * 4)
            self._bat = list(struct.unpack(">" + "I" * max_entries, raw))
            # Each block starts with a sector bitmap, padded to a 512-byte sector.
            bitmap_bytes = ((block_size // 512) + 7) // 8
            self._bitmap_bytes = ((bitmap_bytes + 511) // 512) * 512
            self._payload_start = None
        else:
            raise ImageError(f"unsupported VHD disk type {self.disk_type}")

    def read(self, offset, length):
        if self.disk_type == 2:
            self._file.seek(offset)
            return self._file.read(length)

        out = bytearray()
        while length > 0:
            block = offset // self.block_size
            within = offset % self.block_size
            if block >= len(self._bat):
                out += b"\0" * length
                break
            entry = self._bat[block]
            take = min(length, self.block_size - within)
            if entry == 0xFFFFFFFF:
                out += b"\0" * take
            else:
                self._file.seek(entry * 512 + self._bitmap_bytes + within)
                out += self._file.read(take)
            offset += take
            length -= take
        return bytes(out)

    def write(self, offset, data):
        if self.disk_type == 2:
            self._file.seek(offset)
            self._file.write(data)
            return

        done = 0
        while done < len(data):
            block = offset // self.block_size
            within = offset % self.block_size
            entry = self._bat[block]
            if entry == 0xFFFFFFFF:
                raise ImageError(
                    "write touches an unallocated VHD block — allocate it first "
                    "or export the image to raw"
                )
            take = min(len(data) - done, self.block_size - within)
            self._file.seek(entry * 512 + self._bitmap_bytes + within)
            self._file.write(data[done:done + take])
            offset += take
            done += take

    def flush(self):
        self._file.flush()
        os.fsync(self._file.fileno())

    def close(self):
        self._file.close()


class SliceImage(Image):
    """A partition inside a larger disk image."""

    def __init__(self, base: "Image", offset: int, length: int):
        self._base = base
        self._offset = offset
        self.size = length
        self.kind = base.kind + "+partition"

    def read(self, offset: int, length: int) -> bytes:
        if offset >= self.size:
            return b""
        length = min(length, self.size - offset)
        return self._base.read(self._offset + offset, length)

    def write(self, offset: int, data: bytes) -> None:
        if offset + len(data) > self.size:
            raise ImageError("write past the end of the partition")
        self._base.write(self._offset + offset, data)

    def flush(self) -> None:
        self._base.flush()

    def close(self) -> None:
        self._base.close()


def _has_ext4(image: "Image") -> bool:
    try:
        return image.read(1024 + 0x38, 2) == b"\x53\xef"
    except Exception:
        return False


def find_ext4_partition(image: "Image"):
    """Scans MBR and GPT partition tables for the first ext4 partition."""
    try:
        mbr = image.read(0, 512)
    except Exception:
        return None
    if len(mbr) < 512:
        return None

    # GPT: protective MBR (0xEE) then a header in LBA 1.
    if any(mbr[446 + 16 * i + 4] == 0xEE for i in range(4)):
        try:
            header = image.read(512, 92)
            if header[:8] == b"EFI PART":
                entries_lba = struct.unpack_from("<Q", header, 72)[0]
                count = struct.unpack_from("<I", header, 80)[0]
                entry_size = struct.unpack_from("<I", header, 84)[0] or 128
                count = min(count, 128)
                raw = image.read(entries_lba * 512, count * entry_size)
                for index in range(count):
                    entry = raw[index * entry_size:(index + 1) * entry_size]
                    if len(entry) < 48 or entry[:16] == b"\0" * 16:
                        continue
                    start = struct.unpack_from("<Q", entry, 32)[0] * 512
                    if _has_ext4_at(image, start):
                        length = image.size - start
                        return start, length
        except Exception:
            pass

    for index in range(4):
        entry = mbr[446 + 16 * index:446 + 16 * (index + 1)]
        if len(entry) < 16:
            continue
        ptype = entry[4]
        start = struct.unpack_from("<I", entry, 8)[0] * 512
        sectors = struct.unpack_from("<I", entry, 12)[0]
        if ptype == 0 or start == 0:
            continue
        length = sectors * 512 or (image.size - start)
        if _has_ext4_at(image, start):
            return start, min(length, image.size - start)
    return None


def _has_ext4_at(image: "Image", offset: int) -> bool:
    try:
        return image.read(offset + 1024 + 0x38, 2) == b"\x53\xef"
    except Exception:
        return False


def detect(path: str) -> str:
    with open(path, "rb") as handle:
        head = handle.read(16)
        if head[:4] == struct.pack("<I", SPARSE_MAGIC):
            return "sparse"
        if head[:8] == VHDX_COOKIE:
            return "vhdx"
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        if size >= 512:
            handle.seek(size - 512)
            if handle.read(8) == VHD_COOKIE:
                return "vhd"
    return "raw"


def open_image(path: str, writable: bool = False, offset=None, partition: bool = True) -> Image:
    """Opens any supported container and, if needed, the ext4 partition inside it."""
    kind = detect(path)
    if kind == "sparse":
        image = SparseImage(path, writable)
    elif kind == "vhd":
        image = VhdImage(path, writable)
    elif kind == "vhdx":
        raise ImageError(
            "VHDX is not supported — convert it first: qemu-img convert -f vhdx -O vpc in.vhdx out.vhd"
        )
    else:
        image = RawImage(path, writable)

    if offset is not None:
        return SliceImage(image, offset, image.size - offset)
    if partition and not _has_ext4(image):
        found = find_ext4_partition(image)
        if found:
            return SliceImage(image, found[0], found[1])
    return image


# --------------------------------------------------------------------- writers


def build_sparse(source: str, target: str, block_size: int = 4096) -> None:
    """Wraps a raw image as an Android sparse image (one RAW chunk per run)."""
    size = os.path.getsize(source)
    blocks = (size + block_size - 1) // block_size
    with open(source, "rb") as src, open(target, "wb") as dst:
        dst.write(struct.pack(
            "<IHHHHIIII",
            SPARSE_MAGIC, 1, 0, 28, 12, block_size, blocks, 1, 0,
        ))
        payload = blocks * block_size
        dst.write(struct.pack("<HHII", CHUNK_RAW, 0, blocks, payload + 12))
        remaining = payload
        while remaining > 0:
            chunk = src.read(min(1 << 20, remaining))
            if not chunk:
                break
            dst.write(chunk)
            remaining -= len(chunk)
        if remaining > 0:
            dst.write(b"\0" * remaining)


def build_dynamic_vhd(source: str, target: str, block_size: int = 2 * 1024 * 1024) -> None:
    """Wraps a raw image as a dynamic VHD (2 MiB blocks, all blocks allocated)."""
    size = os.path.getsize(source)
    total_blocks = (size + block_size - 1) // block_size
    bitmap_sectors = ((block_size // 512) + 7) // 8
    bitmap_bytes = ((bitmap_sectors + 511) // 512) * 512
    bat_entries = total_blocks
    bat_bytes = ((bat_entries * 4 + 511) // 512) * 512

    data_offset = 512
    table_offset = data_offset + 1024
    payload_offset = table_offset + bat_bytes

    with open(source, "rb") as src, open(target, "wb") as dst:
        # copy of the hard disk footer (dynamic header region)
        dst.write(b"\0" * 512)
        header = bytearray(1024)
        header[0:8] = b"cxsparse"
        struct.pack_into(">Q", header, 8, 0xFFFFFFFFFFFFFFFF)
        struct.pack_into(">Q", header, 16, table_offset)
        struct.pack_into(">I", header, 24, 0x00010000)   # version
        struct.pack_into(">I", header, 28, bat_entries)
        struct.pack_into(">I", header, 32, block_size)
        struct.pack_into(">I", header, 36, 0)            # checksum (optional)
        dst.write(bytes(header))

        bat = [0xFFFFFFFF] * bat_entries
        payload = bytearray()
        sector_cursor = payload_offset // 512
        for index in range(total_blocks):
            bat[index] = sector_cursor
            block = src.read(block_size)
            block = block.ljust(block_size, b"\0")
            # bitmap sector: every sector present
            bitmap = bytearray(bitmap_bytes)
            for sector in range(block_size // 512):
                bitmap[sector // 8] |= 1 << (sector % 8)
            dst.seek(sector_cursor * 512)
            dst.write(bytes(bitmap))
            dst.write(block)
            sector_cursor += (bitmap_bytes + block_size) // 512

        dst.seek(table_offset)
        dst.write(struct.pack(">" + "I" * bat_entries, *bat))

        footer = _vhd_footer(size, block_size, bat_entries, table_offset)
        dst.seek(0)
        dst.write(footer)
        dst.seek(0, os.SEEK_END)
        dst.write(footer)


def _vhd_footer(size: int, block_size: int, entries: int, table_offset: int) -> bytes:
    footer = bytearray(512)
    footer[0:8] = VHD_COOKIE
    struct.pack_into(">I", footer, 8, 0x00010000)        # features
    struct.pack_into(">I", footer, 12, 0x00010000)       # version
    struct.pack_into(">Q", footer, 16, 0xFFFFFFFFFFFFFFFF)  # data offset (dynamic header)
    struct.pack_into(">I", footer, 24, 0)                # timestamp
    struct.pack_into(">Q", footer, 16, 512)              # dynamic header offset
    footer[28:32] = b"armr"                              # creator app
    struct.pack_into(">I", footer, 32, 0x00010000)       # creator version
    footer[36:40] = b"Wi2k"                              # creator OS
    struct.pack_into(">Q", footer, 40, size)             # original size
    struct.pack_into(">Q", footer, 48, size)             # current size
    struct.pack_into(">I", footer, 56, block_size)       # disk geometry
    struct.pack_into(">I", footer, 60, 3)                # disk type: dynamic
    struct.pack_into(">I", footer, 64, 0)                # checksum placeholder
    footer[68:84] = b"armora-imagetool"[:16].ljust(16, b"\0")
    footer[84] = 0                                       # saved state
    checksum = (~sum(footer)) & 0xFFFFFFFF
    struct.pack_into(">I", footer, 64, checksum)
    return bytes(footer)
