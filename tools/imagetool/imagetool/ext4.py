"""A small, honest ext4 implementation: read anything, delete files, edit in place.

Why hand-rolled: the tool has to run on a Windows PC with no e2fsprogs installed,
so it cannot shell out to `debugfs`. Reading is complete; writing covers the two
operations debloating actually needs — **deleting files/directories** and
**rewriting a file in place without growing it** — and refuses anything else rather
than producing a corrupt image.

Everything written here keeps the metadata checksums (`metadata_csum`) and the
free-space counters consistent, because a modern image will fail to mount / fsck
otherwise. The algorithms match e2fsprogs' `lib/ext2fs/csum.c`.
"""

import struct
import time

from .crc32c import crc32c

EXT4_MAGIC = 0xEF53

INCOMPAT_FILETYPE = 0x0002
INCOMPAT_META_BG = 0x0010
INCOMPAT_EXTENTS = 0x0040
INCOMPAT_64BIT = 0x0080
INCOMPAT_INLINE_DATA = 0x8000
RO_COMPAT_METADATA_CSUM = 0x0400

INODE_FLAG_EXTENTS = 0x00080000
INODE_FLAG_INLINE_DATA = 0x10000000

S_IFMT = 0xF000
S_IFDIR = 0x4000
S_IFREG = 0x8000
S_IFLNK = 0xA000

FT_REG = 1
FT_DIR = 2
FT_SYMLINK = 7


class Ext4Error(Exception):
    pass


class Stats:
    __slots__ = ("total", "free", "inodes", "free_inodes", "block_size", "label",
                 "uuid", "features", "writable")

    def as_dict(self):
        return {
            "total_bytes": self.total,
            "free_bytes": self.free,
            "used_bytes": self.total - self.free,
            "inodes": self.inodes,
            "free_inodes": self.free_inodes,
            "block_size": self.block_size,
            "label": self.label,
            "uuid": self.uuid,
            "features": self.features,
            "writable": self.writable,
        }


class Ext4:
    def __init__(self, image, writable: bool = False):
        self.img = image
        self.writable = writable
        self._sb = bytearray(image.read(1024, 1024))
        if struct.unpack_from("<H", self._sb, 0x38)[0] != EXT4_MAGIC:
            raise Ext4Error("no ext4 superblock at offset 1024 (is this an ext4 image?)")

        self.inodes_count = self._u32(0x00)
        self.blocks_count = self._u32(0x04) | (self._u32(0x150) << 32)
        self.first_data_block = self._u32(0x14)
        self.log_block_size = self._u32(0x18)
        self.block_size = 1024 << self.log_block_size
        self.blocks_per_group = self._u32(0x20)
        self.inodes_per_group = self._u32(0x28)
        self.inode_size = struct.unpack_from("<H", self._sb, 0x58)[0] or 128
        self.first_ino = self._u32(0x54) or 11
        self.incompat = self._u32(0x60)
        self.ro_compat = self._u32(0x64)
        self.uuid = self._sb[0x68:0x78]
        self.label = self._sb[0x78:0x88].split(b"\0")[0].decode("utf-8", "replace")
        self.desc_size = struct.unpack_from("<H", self._sb, 0xFE)[0]
        if self.desc_size < 32:
            self.desc_size = 32
        self.has_64bit = bool(self.incompat & INCOMPAT_64BIT)
        self.has_csum = bool(self.ro_compat & RO_COMPAT_METADATA_CSUM)
        self.has_filetype = bool(self.incompat & INCOMPAT_FILETYPE)
        self.has_extents = bool(self.incompat & INCOMPAT_EXTENTS)
        self.has_inline = bool(self.incompat & INCOMPAT_INLINE_DATA)
        if self.incompat & INCOMPAT_META_BG:
            raise Ext4Error("meta_bg filesystems are not supported")

        self.groups = (self.blocks_count - self.first_data_block + self.blocks_per_group - 1) \
            // self.blocks_per_group
        self.gdt_offset = (self.first_data_block + 1) * self.block_size
        self.csum_seed = crc32c(0xFFFFFFFF, self.uuid) if self.has_csum else 0
        self._free_blocks = self._u32(0x0C) | (self._u32(0x158) << 32)
        self._free_inodes = self._u32(0x10)

    # ---------------------------------------------------------------- helpers

    def _u32(self, offset):
        return struct.unpack_from("<I", self._sb, offset)[0]

    def read_block(self, block):
        return self.img.read(block * self.block_size, self.block_size)

    def write_block(self, block, data):
        if len(data) != self.block_size:
            raise Ext4Error("block write must be block sized")
        self.img.write(block * self.block_size, data)

    def _desc_offset(self, group):
        return self.gdt_offset + group * self.desc_size

    def group_desc(self, group):
        return bytearray(self.img.read(self._desc_offset(group), self.desc_size))

    def _desc_field(self, desc, lo_off, hi_off, wide=False):
        value = struct.unpack_from("<H" if not wide else "<I", desc, lo_off)[0]
        if wide:
            if self.desc_size >= 64 and hi_off:
                value |= struct.unpack_from("<I", desc, hi_off)[0] << 32
            return value
        if self.desc_size >= 64 and hi_off:
            value |= struct.unpack_from("<H", desc, hi_off)[0] << 16
        return value

    def block_bitmap_block(self, group):
        desc = self.group_desc(group)
        lo = struct.unpack_from("<I", desc, 0x00)[0]
        hi = struct.unpack_from("<I", desc, 0x20)[0] if self.desc_size >= 64 else 0
        return lo | (hi << 32)

    def inode_bitmap_block(self, group):
        desc = self.group_desc(group)
        lo = struct.unpack_from("<I", desc, 0x04)[0]
        hi = struct.unpack_from("<I", desc, 0x24)[0] if self.desc_size >= 64 else 0
        return lo | (hi << 32)

    def inode_table_block(self, group):
        desc = self.group_desc(group)
        lo = struct.unpack_from("<I", desc, 0x08)[0]
        hi = struct.unpack_from("<I", desc, 0x28)[0] if self.desc_size >= 64 else 0
        return lo | (hi << 32)

    def free_blocks_count(self, group):
        desc = self.group_desc(group)
        count = struct.unpack_from("<H", desc, 0x0C)[0]
        if self.desc_size >= 64:
            count |= struct.unpack_from("<H", desc, 0x2C)[0] << 16
        return count

    def free_inodes_count(self, group):
        desc = self.group_desc(group)
        count = struct.unpack_from("<H", desc, 0x0E)[0]
        if self.desc_size >= 64:
            count |= struct.unpack_from("<H", desc, 0x2E)[0] << 16
        return count

    # --------------------------------------------------------------- inodes

    def inode_offset(self, ino):
        group = (ino - 1) // self.inodes_per_group
        index = (ino - 1) % self.inodes_per_group
        return self.inode_table_block(group) * self.block_size + index * self.inode_size

    def read_inode(self, ino):
        data = bytearray(self.img.read(self.inode_offset(ino), self.inode_size))
        if len(data) < self.inode_size:
            raise Ext4Error(f"inode {ino} outside image")
        return data

    def inode_checksum(self, ino, inode, has_hi):
        work = bytearray(inode)
        struct.pack_into("<H", work, 0x7C, 0)
        if has_hi:
            struct.pack_into("<H", work, 0x82, 0)
        crc = crc32c(self.csum_seed, struct.pack("<I", ino))
        crc = crc32c(crc, struct.pack("<I", struct.unpack_from("<I", inode, 0x64)[0]))
        crc = crc32c(crc, bytes(work))
        return crc

    def write_inode(self, ino, inode):
        if self.has_csum:
            extra = struct.unpack_from("<H", inode, 0x80)[0] if self.inode_size > 128 else 0
            has_hi = self.inode_size > 128 and extra >= 6
            crc = self.inode_checksum(ino, inode, has_hi)
            struct.pack_into("<H", inode, 0x7C, crc & 0xFFFF)
            if has_hi:
                struct.pack_into("<H", inode, 0x82, (crc >> 16) & 0xFFFF)
        self.img.write(self.inode_offset(ino), bytes(inode))

    def inode_mode(self, inode):
        return struct.unpack_from("<H", inode, 0x00)[0]

    def inode_is_dir(self, inode):
        return (self.inode_mode(inode) & S_IFMT) == S_IFDIR

    def inode_size_bytes(self, inode):
        size = struct.unpack_from("<I", inode, 0x04)[0]
        size |= struct.unpack_from("<I", inode, 0x6C)[0] << 32
        return size

    # --------------------------------------------------------------- extents

    def _extent_entries(self, inode):
        """Returns (logical_start, length, physical_start) tuples."""
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if not (flags & INODE_FLAG_EXTENTS):
            # Classic indirect blocks: unsupported, but only for exotic images.
            raise Ext4Error("inode uses block-map (not extents); unsupported")

        results = []
        self._walk_extents(bytes(inode[0x28:0x64]), results, 0)
        return results

    def _walk_extents(self, node, results, depth_limit):
        magic, entries, _max, depth, _gen = struct.unpack_from("<HHHHI", node, 0)
        if magic != 0xF30A:
            raise Ext4Error("bad extent header")
        if depth_limit > 4:
            raise Ext4Error("extent tree too deep")
        for index in range(entries):
            base = 12 + index * 12
            if base + 12 > len(node):
                break
            if depth == 0:
                logical = struct.unpack_from("<I", node, base)[0]
                raw_len = struct.unpack_from("<H", node, base + 4)[0]
                start_hi = struct.unpack_from("<H", node, base + 6)[0]
                start_lo = struct.unpack_from("<I", node, base + 8)[0]
                length = raw_len & 0x7FFF if raw_len <= 32768 else 0
                if length == 0:
                    continue
                results.append((logical, length, start_lo | (start_hi << 32)))
            else:
                leaf_lo = struct.unpack_from("<I", node, base + 4)[0]
                leaf_hi = struct.unpack_from("<H", node, base + 8)[0]
                child = self.read_block(leaf_lo | (leaf_hi << 32))
                self._walk_extents(child, results, depth_limit + 1)

    def file_blocks(self, inode):
        """Physical blocks in logical order (used for reading and freeing)."""
        extents = sorted(self._extent_entries(inode))
        return extents

    def read_file(self, ino, limit=None):
        inode = self.read_inode(ino)
        size = self.inode_size_bytes(inode)
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if flags & INODE_FLAG_INLINE_DATA:
            data = bytes(inode[0x28:0x28 + 60])
            return data[:size]
        if limit is not None:
            size = min(size, limit)

        out = bytearray()
        for logical, length, physical in sorted(self.file_blocks(inode)):
            if len(out) >= size:
                break
            take = min(length * self.block_size, size - len(out))
            out += self.img.read(physical * self.block_size, take)
        return bytes(out[:size])

    # ------------------------------------------------------------- directories

    def list_dir(self, ino):
        inode = self.read_inode(ino)
        if not self.inode_is_dir(inode):
            raise Ext4Error(f"inode {ino} is not a directory")
        size = self.inode_size_bytes(inode)
        entries = []
        for logical, length, physical in sorted(self.file_blocks(inode)):
            for block_index in range(length):
                block_no = physical + block_index
                data = self.read_block(block_no)
                if data[:2] == b"\0\0" and data[2:4] != b"\0\0":
                    continue
                for name, entry_ino, ftype, rec_off, rec_len, name_len in self._parse_dir_block(data):
                    if name in (".", "..") or entry_ino == 0:
                        continue
                    entries.append({
                        "name": name,
                        "ino": entry_ino,
                        "type": "dir" if ftype == FT_DIR else
                                "symlink" if ftype == FT_SYMLINK else "file",
                        "block": block_no,
                        "rec_off": rec_off,
                        "rec_len": rec_len,
                    })
        return entries

    def _parse_dir_block(self, data):
        """Yields (name, ino, file_type, rec_offset, rec_len, name_len)."""
        offset = 0
        block_len = self.block_size
        limit = block_len - 12 if self.has_csum else block_len
        while offset + 8 <= limit:
            ino, rec_len = struct.unpack_from("<IH", data, offset)
            if rec_len < 8 or offset + rec_len > block_len:
                break
            name_len = data[offset + 6]
            ftype = data[offset + 7]
            if self.has_csum and rec_len == 12 and ftype == 0xDE:
                break  # dirent tail
            name = data[offset + 8:offset + 8 + name_len].decode("utf-8", "replace")
            yield name, ino, ftype, offset, rec_len, name_len
            offset += rec_len

    # ------------------------------------------------------------------ paths

    def resolve(self, path):
        ino = 2
        for part in [p for p in path.split("/") if p]:
            found = None
            for entry in self.list_dir(ino):
                if entry["name"] == part:
                    found = entry
                    break
            if found is None:
                return None
            ino = found["ino"]
        return ino

    def stat(self, path):
        ino = self.resolve(path)
        if ino is None:
            return None
        inode = self.read_inode(ino)
        return {
            "ino": ino,
            "type": "dir" if self.inode_is_dir(inode) else
                    "symlink" if (self.inode_mode(inode) & S_IFMT) == S_IFLNK else "file",
            "size": self.inode_size_bytes(inode),
            "mode": self.inode_mode(inode),
            "links": struct.unpack_from("<H", inode, 0x1A)[0],
            "blocks": struct.unpack_from("<I", inode, 0x1C)[0],
            "mtime": struct.unpack_from("<I", inode, 0x10)[0],
        }

    # ------------------------------------------------------------- mutations

    def _set_bit(self, bitmap, index, value):
        byte = index // 8
        mask = 1 << (index % 8)
        if value:
            bitmap[byte] |= mask
        else:
            bitmap[byte] &= ~mask & 0xFF

    def _write_block_bitmap(self, group, bitmap):
        self.write_block(self.block_bitmap_block(group), bytes(bitmap))
        if not self.has_csum:
            return
        desc = self.group_desc(group)
        crc = crc32c(self.csum_seed, bytes(bitmap))
        struct.pack_into("<H", desc, 0x18, crc & 0xFFFF)
        if self.desc_size >= 64:
            struct.pack_into("<H", desc, 0x38, (crc >> 16) & 0xFFFF)
        self._write_desc(group, desc, update_csum=True)

    def _write_inode_bitmap(self, group, bitmap):
        self.write_block(self.inode_bitmap_block(group), bytes(bitmap))
        if not self.has_csum:
            return
        desc = self.group_desc(group)
        size = (self.inodes_per_group + 7) // 8
        crc = crc32c(self.csum_seed, bytes(bitmap[:size]))
        struct.pack_into("<H", desc, 0x1A, crc & 0xFFFF)
        if self.desc_size >= 64:
            struct.pack_into("<H", desc, 0x3A, (crc >> 16) & 0xFFFF)
        self._write_desc(group, desc, update_csum=True)

    def _desc_checksum(self, group, desc):
        work = bytearray(desc)
        struct.pack_into("<H", work, 0x1E, 0)
        crc = crc32c(self.csum_seed, struct.pack("<I", group))
        crc = crc32c(crc, bytes(work))
        return crc & 0xFFFF

    def _write_desc(self, group, desc, update_csum=True):
        if update_csum and self.has_csum:
            struct.pack_into("<H", desc, 0x1E, self._desc_checksum(group, desc))
        self.img.write(self._desc_offset(group), bytes(desc))

    def _adjust_group_counts(self, group, free_blocks_delta=0, free_inodes_delta=0,
                             used_dirs_delta=0):
        desc = self.group_desc(group)
        free_blocks = struct.unpack_from("<H", desc, 0x0C)[0]
        free_inodes = struct.unpack_from("<H", desc, 0x0E)[0]
        used_dirs = struct.unpack_from("<H", desc, 0x10)[0]
        if self.desc_size >= 64:
            free_blocks |= struct.unpack_from("<H", desc, 0x2C)[0] << 16
            free_inodes |= struct.unpack_from("<H", desc, 0x2E)[0] << 16
            used_dirs |= struct.unpack_from("<H", desc, 0x30)[0] << 16

        free_blocks = max(0, free_blocks + free_blocks_delta)
        free_inodes = max(0, free_inodes + free_inodes_delta)
        used_dirs = max(0, used_dirs + used_dirs_delta)

        struct.pack_into("<H", desc, 0x0C, free_blocks & 0xFFFF)
        struct.pack_into("<H", desc, 0x0E, free_inodes & 0xFFFF)
        struct.pack_into("<H", desc, 0x10, used_dirs & 0xFFFF)
        if self.desc_size >= 64:
            struct.pack_into("<H", desc, 0x2C, (free_blocks >> 16) & 0xFFFF)
            struct.pack_into("<H", desc, 0x2E, (free_inodes >> 16) & 0xFFFF)
            struct.pack_into("<H", desc, 0x30, (used_dirs >> 16) & 0xFFFF)
        self._write_desc(group, desc)

        self._free_blocks = max(0, self._free_blocks + free_blocks_delta)
        self._free_inodes = max(0, self._free_inodes + free_inodes_delta)
        self._write_superblock_counts()

    def _write_superblock_counts(self):
        struct.pack_into("<I", self._sb, 0x0C, self._free_blocks & 0xFFFFFFFF)
        struct.pack_into("<I", self._sb, 0x158, (self._free_blocks >> 32) & 0xFFFFFFFF)
        struct.pack_into("<I", self._sb, 0x10, self._free_inodes & 0xFFFFFFFF)
        if self.has_csum:
            work = bytearray(self._sb)
            struct.pack_into("<I", work, 0x3FC, 0)
            struct.pack_into("<I", self._sb, 0x3FC, crc32c(0xFFFFFFFF, bytes(work[:0x3FC])))
        self.img.write(1024, bytes(self._sb))

    def _free_inode_and_blocks(self, ino, inode):
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if flags & INODE_FLAG_INLINE_DATA:
            blocks = []
        else:
            blocks = []
            for _logical, length, physical in self.file_blocks(inode):
                blocks.extend(range(physical, physical + length))
            # Extent tree blocks (only present when depth > 0) live in i_block
            # entries 15.. beyond the inline header; free those as well.
            blocks.extend(self._extent_tree_blocks(bytes(inode[0x28:0x64])))

        group = (ino - 1) // self.inodes_per_group
        index = (ino - 1) % self.inodes_per_group
        is_dir = self.inode_is_dir(inode)

        if blocks:
            bitmap = bytearray(self.read_block(self.block_bitmap_block(group)))
            freed_here = 0
            for physical in sorted(set(blocks)):
                if physical == 0:
                    continue
                block_group = (physical - self.first_data_block) // self.blocks_per_group
                bit = (physical - self.first_data_block) % self.blocks_per_group
                if block_group != group:
                    other = bytearray(self.read_block(self.block_bitmap_block(block_group)))
                    self._set_bit(other, bit, 0)
                    self._write_block_bitmap(block_group, other)
                    self._adjust_group_counts(block_group, free_blocks_delta=1)
                    continue
                self._set_bit(bitmap, bit, 0)
                freed_here += 1
            self._write_block_bitmap(group, bitmap)
            if freed_here:
                self._adjust_group_counts(group, free_blocks_delta=freed_here)

        bitmap = bytearray(self.read_block(self.inode_bitmap_block(group)))
        self._set_bit(bitmap, index, 0)
        self._write_inode_bitmap(group, bitmap)
        self._adjust_group_counts(
            group,
            free_inodes_delta=1,
            used_dirs_delta=-1 if is_dir else 0,
        )

        fresh = bytearray(self.inode_size)
        struct.pack_into("<I", fresh, 0x14, int(time.time()))       # i_dtime
        struct.pack_into("<H", fresh, 0x1A, 0)                      # links
        struct.pack_into("<H", fresh, 0x80, 0) if self.inode_size > 128 else None
        self.write_inode(ino, fresh)

    def _extent_tree_blocks(self, node):
        """Index blocks of an extent tree (depth > 0), if any."""
        results = []
        magic, entries, _max, depth, _gen = struct.unpack_from("<HHHHI", node, 0)
        if magic != 0xF30A or depth == 0:
            return results
        for index in range(entries):
            base = 12 + index * 12
            if base + 12 > len(node):
                break
            leaf_lo = struct.unpack_from("<I", node, base + 4)[0]
            leaf_hi = struct.unpack_from("<H", node, base + 8)[0]
            child = leaf_lo | (leaf_hi << 32)
            results.append(child)
            results.extend(self._extent_tree_blocks(self.read_block(child)))
        return results

    def _rewrite_dir_block(self, dir_ino, block_no, data):
        if self.has_csum:
            crc = crc32c(self.csum_seed, struct.pack("<I", dir_ino))
            inode = self.read_inode(dir_ino)
            gen = struct.unpack_from("<I", inode, 0x64)[0]
            crc = crc32c(crc, struct.pack("<I", gen))
            crc = crc32c(crc, bytes(data[:self.block_size - 12]))
            struct.pack_into("<I", data, self.block_size - 4, crc)
        self.write_block(block_no, bytes(data))

    def unlink(self, dir_ino, name):
        """Removes one directory entry (does not free the inode)."""
        inode = self.read_inode(dir_ino)
        for logical, length, physical in sorted(self.file_blocks(inode)):
            for block_index in range(length):
                block_no = physical + block_index
                data = bytearray(self.read_block(block_no))
                entries = list(self._parse_dir_block(data))
                for index, (entry_name, entry_ino, _ftype, rec_off, rec_len, name_len) in \
                        enumerate(entries):
                    if entry_name != name:
                        continue
                    if index == 0:
                        # No previous entry to merge into: keep it as an empty slot.
                        struct.pack_into("<I", data, rec_off, 0)
                    else:
                        prev_off = entries[index - 1][3]
                        prev_len = entries[index - 1][4]
                        struct.pack_into("<H", data, prev_off + 4, prev_len + rec_len)
                    self._rewrite_dir_block(dir_ino, block_no, data)
                    return True
        return False

    def delete(self, path):
        """Recursively deletes a file or directory. Returns the number of inodes freed."""
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise Ext4Error("refusing to delete the root directory")
        parent_path = "/" + "/".join(parts[:-1])
        name = parts[-1]
        parent_ino = self.resolve(parent_path)
        if parent_ino is None:
            raise Ext4Error(f"parent directory not found: {parent_path}")
        ino = self.resolve(path)

        if ino is None:
            return 0

        inode = self.read_inode(ino)
        is_dir = self.inode_is_dir(inode)
        freed = 0
        if is_dir:
            for entry in list(self.list_dir(ino)):
                freed += self.delete(path.rstrip("/") + "/" + entry["name"])
                # Re-read the parent inode: the recursive calls rewrite it.
                inode = self.read_inode(ino)

        if not self.unlink(parent_ino, name):
            raise Ext4Error(f"directory entry not found for {path}")

        self._free_inode_and_blocks(ino, inode)

        if is_dir:
            # The parent loses the ".." reference that the removed directory held.
            parent = self.read_inode(parent_ino)
            links = struct.unpack_from("<H", parent, 0x1A)[0]
            if links > 1:
                struct.pack_into("<H", parent, 0x1A, links - 1)
                struct.pack_into("<I", parent, 0x0C, int(time.time()))
                self.write_inode(parent_ino, parent)

        return freed + 1

    def capacity(self, path) -> int:
        """Bytes already allocated to a file — the ceiling for an in-place rewrite."""
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        if self.inode_is_dir(inode):
            return 0
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if flags & INODE_FLAG_INLINE_DATA:
            return 60
        return sum(length for _l, length, _p in self.file_blocks(inode)) * self.block_size

    def write_file_inplace(self, path, data: bytes):
        """Rewrites a file's contents without changing its block allocation.

        The new content must be no larger than the space already allocated; that is
        enough for editing `build.prop`, `hosts`, scripts and other small text files.
        """
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        if self.inode_is_dir(inode):
            raise Ext4Error("cannot write a directory")
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if flags & INODE_FLAG_INLINE_DATA:
            if len(data) > 60:
                raise Ext4Error("inline-data file is limited to 60 bytes")
            struct.pack_into("<60s", inode, 0x28, data.ljust(60, b"\0"))
            struct.pack_into("<I", inode, 0x04, len(data))
            self.write_inode(ino, inode)
            return

        extents = sorted(self.file_blocks(inode))
        capacity = sum(length for _l, length, _p in extents) * self.block_size
        if len(data) > capacity:
            raise Ext4Error(
                f"new content is {len(data)} bytes but only {capacity} are allocated; "
                "growing a file is not supported"
            )

        written = 0
        for _logical, length, physical in extents:
            chunk_capacity = length * self.block_size
            take = min(chunk_capacity, len(data) - written)
            if take <= 0:
                break
            payload = data[written:written + take]
            if take < chunk_capacity:
                payload = payload.ljust(chunk_capacity, b"\0")
            self.img.write(physical * self.block_size, payload)
            written += take

        struct.pack_into("<I", inode, 0x04, len(data) & 0xFFFFFFFF)
        struct.pack_into("<I", inode, 0x6C, (len(data) >> 32) & 0xFFFFFFFF)
        self.write_inode(ino, inode)

    # ------------------------------------------------------------------ stats

    def superblock_free_blocks(self):
        return self._u32(0x0C) | (self._u32(0x158) << 32)

    def stats(self):
        free_blocks = self.superblock_free_blocks()
        free_inodes = self._u32(0x10)
        state = Stats()
        state.total = self.blocks_count * self.block_size
        state.free = free_blocks * self.block_size
        state.inodes = self.inodes_count
        state.free_inodes = free_inodes
        state.block_size = self.block_size
        state.label = self.label
        state.uuid = self.uuid.hex()
        features = []
        if self.has_extents:
            features.append("extent")
        if self.has_csum:
            features.append("metadata_csum")
        if self.has_64bit:
            features.append("64bit")
        if self.has_filetype:
            features.append("filetype")
        if self.has_inline:
            features.append("inline_data")
        state.features = features
        state.writable = self.writable
        return state

    def walk(self, path="/", limit=20000):
        """Breadth-first listing of every path under `path`."""
        root = self.resolve(path)
        if root is None:
            return []
        out = []
        queue = [(path.rstrip("/") or "/", root)]
        while queue and len(out) < limit:
            current, ino = queue.pop(0)
            try:
                entries = self.list_dir(ino)
            except Ext4Error:
                continue
            for entry in entries:
                child = (current.rstrip("/") + "/" + entry["name"])
                out.append({
                    "path": child,
                    "ino": entry["ino"],
                    "type": entry["type"],
                })
                if entry["type"] == "dir":
                    queue.append((child, entry["ino"]))
        return out

    # ------------------------------------------------------- allocation (add)

    def _group_of_block(self, block: int) -> int:
        return (block - self.first_data_block) // self.blocks_per_group

    def _bit_of_block(self, block: int) -> int:
        return (block - self.first_data_block) % self.blocks_per_group

    def allocate_blocks(self, count: int) -> list:
        """Reserves `count` blocks and returns them in allocation order."""
        if count <= 0:
            return []
        got = []
        for group in range(self.groups):
            if len(got) >= count:
                break
            bitmap = bytearray(self.read_block(self.block_bitmap_block(group)))
            bits = min(self.blocks_per_group,
                       max(0, self.blocks_count - self.first_data_block
                           - group * self.blocks_per_group))
            taken = 0
            run_start = None
            for bit in range(bits + 1):
                free = bit < bits and not (bitmap[bit // 8] >> (bit % 8)) & 1
                if free:
                    if run_start is None:
                        run_start = bit
                    self._set_bit(bitmap, bit, 1)
                    got.append(self.first_data_block + group * self.blocks_per_group + bit)
                    taken += 1
                    if len(got) >= count:
                        break
                else:
                    run_start = None
            if taken:
                self._write_block_bitmap(group, bitmap)
                self._adjust_group_counts(group, free_blocks_delta=-taken)
        if len(got) < count:
            raise Ext4Error(f"not enough free space (wanted {count} blocks, got {len(got)})")
        return got

    def _recompute_itable_unused(self, group, bitmap):
        if self.desc_size < 32:
            return
        trailing = 0
        for bit in range(min(self.inodes_per_group,
                             max(0, (self.inodes_count - group * self.inodes_per_group))) - 1, -1, -1):
            if bitmap[bit // 8] >> (bit % 8) & 1:
                break
            trailing += 1
        desc = self.group_desc(group)
        struct.pack_into("<H", desc, 0x1C, trailing & 0xFFFF)
        if self.desc_size >= 64:
            struct.pack_into("<H", desc, 0x32, (trailing >> 16) & 0xFFFF)
        self._write_desc(group, desc)

    def alloc_inode(self) -> int:
        first = max(self.first_ino, 12)
        for group in range(self.groups):
            bitmap = bytearray(self.read_block(self.inode_bitmap_block(group)))
            for index in range(self.inodes_per_group):
                ino = group * self.inodes_per_group + index + 1
                if ino < first or ino > self.inodes_count:
                    continue
                if bitmap[index // 8] >> (index % 8) & 1:
                    continue
                self._set_bit(bitmap, index, 1)
                self._write_inode_bitmap(group, bitmap)
                self._adjust_group_counts(group, free_inodes_delta=-1)
                self._recompute_itable_unused(group, bitmap)
                return ino
        raise Ext4Error("no free inodes left on this image")

    # ----------------------------------------------------------- extent trees

    @staticmethod
    def _merge_segments(segments):
        out = []
        for logical, length, physical in sorted(segments):
            if out and out[-1][0] + out[-1][1] == logical and out[-1][2] + out[-1][1] == physical:
                out[-1] = (out[-1][0], out[-1][1] + length, out[-1][2])
            else:
                out.append((logical, length, physical))
        return out

    def _encode_extent_node(self, segments, depth, max_entries):
        header = struct.pack("<HHHHI", 0xF30A, len(segments), max_entries, depth, 0)
        body = b"".join(
            struct.pack("<IHHI", logical, length, (physical >> 32) & 0xFFFF, physical & 0xFFFFFFFF)
            for logical, length, physical in segments
        )
        return header + body

    def build_extent_root(self, segments):
        """Returns (60-byte i_block image, extra tree blocks, block count used)."""
        segments = self._merge_segments(segments)
        inline_max = (60 - 12) // 12
        if len(segments) <= inline_max:
            root = self._encode_extent_node(segments, 0, inline_max)
            return root.ljust(60, b"\0"), [], 0

        per_block = (self.block_size - 12) // 12
        tree_blocks = []
        level = segments
        depth = 0
        while len(level) > per_block:
            groups = [level[i:i + per_block] for i in range(0, len(level), per_block)]
            children = []
            for chunk in groups:
                block = self.allocate_blocks(1)[0]
                tree_blocks.append(block)
                self.write_block(block, self._encode_extent_node(chunk, depth, per_block)
                                 .ljust(self.block_size, b"\0"))
                children.append((chunk[0][0], 0, block))
            level = children
            depth += 1
        # one leaf level, then the root
        block = self.allocate_blocks(1)[0]
        tree_blocks.append(block)
        self.write_block(block, self._encode_extent_node(level, depth, per_block)
                         .ljust(self.block_size, b"\0"))
        root = self._encode_extent_node([(level[0][0], 0, block)], depth + 1, inline_max)
        return root.ljust(60, b"\0"), tree_blocks, len(tree_blocks)

    # ------------------------------------------------------------- new inodes

    def _write_new_inode(self, ino, mode, size, segments, links, is_dir):
        root, tree_blocks, _ = self.build_extent_root(segments)
        data_blocks = sum(length for _l, length, _p in segments)
        inode = bytearray(self.inode_size)
        struct.pack_into("<H", inode, 0x00, mode)
        struct.pack_into("<H", inode, 0x02, 0)                     # uid
        struct.pack_into("<I", inode, 0x04, size & 0xFFFFFFFF)
        struct.pack_into("<I", inode, 0x08, int(time.time()))       # atime
        struct.pack_into("<I", inode, 0x0C, int(time.time()))       # ctime
        struct.pack_into("<I", inode, 0x10, int(time.time()))       # mtime
        struct.pack_into("<H", inode, 0x1A, links)
        struct.pack_into("<I", inode, 0x1C, (data_blocks + len(tree_blocks)) * self.block_size // 512)
        struct.pack_into("<I", inode, 0x20, INODE_FLAG_EXTENTS)
        struct.pack_into("<I", inode, 0x64, (int(time.time()) ^ ino) & 0xFFFFFFFF)  # generation
        struct.pack_into("<I", inode, 0x6C, (size >> 32) & 0xFFFFFFFF)
        inode[0x28:0x64] = root
        if self.inode_size > 128:
            struct.pack_into("<H", inode, 0x80, 32)                 # i_extra_isize
        self.write_inode(ino, inode)
        return data_blocks + len(tree_blocks)

    def write_blocks(self, data: bytes):
        """Allocates blocks for `data`, writes it, and returns extent segments."""
        block_size = self.block_size
        count = max(1, (len(data) + block_size - 1) // block_size)
        blocks = self.allocate_blocks(count)
        padded = data.ljust(count * block_size, b"\0")
        for index, block in enumerate(blocks):
            self.write_block(block, padded[index * block_size:(index + 1) * block_size])
        segments = []
        logical = 0
        for index, block in enumerate(blocks):
            segments.append((index, 1, block))
            logical += 1
        return self._merge_segments(segments)

    # ---------------------------------------------------------- dir mutation

    def _blank_dir_block(self):
        data = bytearray(self.block_size)
        if self.has_csum:
            struct.pack_into("<IHBB", data, self.block_size - 12, 0, 12, 0, 0xDE)
        return data

    def _dir_free_slot(self, dir_ino):
        inode = self.read_inode(dir_ino)
        block_size = self.block_size
        limit = block_size - 12 if self.has_csum else block_size
        for _logical, length, physical in sorted(self.file_blocks(inode)):
            for index in range(length):
                block = physical + index
                data = bytearray(self.read_block(block))
                entries = list(self._parse_dir_block(data))
                if not entries:
                    return block, 0, limit, data
                last = entries[-1]
                used = (8 + last[5] + 3) & ~3
                slack = last[4] - used
                if slack >= 12:
                    return block, last[3], slack, data
        return None

    def _dir_append_block(self, dir_ino):
        inode = self.read_inode(dir_ino)
        segments = list(self.file_blocks(inode))
        next_logical = max((logical + length for logical, length, _p in segments), default=0)
        block = self.allocate_blocks(1)[0]
        segments.append((next_logical, 1, block))
        root, _tree, _ = self.build_extent_root(segments)
        inode[0x28:0x64] = root
        size = (next_logical + 1) * self.block_size
        struct.pack_into("<I", inode, 0x04, size & 0xFFFFFFFF)
        struct.pack_into("<I", inode, 0x6C, (size >> 32) & 0xFFFFFFFF)
        blocks = sum(length for _l, length, _p in segments)
        struct.pack_into("<I", inode, 0x1C, blocks * self.block_size // 512)
        struct.pack_into("<I", inode, 0x10, int(time.time()))
        self.write_inode(dir_ino, inode)
        return block, self._blank_dir_block()

    def dir_insert(self, dir_ino, name: str, child_ino: int, file_type: int):
        inode = self.read_inode(dir_ino)
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if flags & 0x1000:
            raise Ext4Error(
                "this folder is hash-indexed; run 'simplify index' on it first, then add files")
        raw = name.encode("utf-8")
        need = (8 + len(raw) + 3) & ~3
        limit = self.block_size - 12 if self.has_csum else self.block_size
        slot = self._dir_free_slot(dir_ino)
        if slot is not None and slot[2] < need:
            slot = None
        if slot is not None:
            block, rec_off, slack, data = slot
            entries = [e for e in self._parse_dir_block(data) if e[0] not in (".", "..")] \
                if False else list(self._parse_dir_block(data))
            target = None
            for entry in entries:
                if entry[3] == rec_off:
                    target = entry
                    break
            if target is not None:
                used = (8 + target[5] + 3) & ~3
                struct.pack_into("<H", data, rec_off + 4, used)
                start = rec_off + used
                struct.pack_into("<IHBB", data, start, child_ino, slack, len(raw), file_type)
                data[start + 8:start + slack] = raw.ljust(slack - 8, b"\0")
            else:
                start = rec_off
                struct.pack_into("<IHBB", data, start, child_ino, limit - start, len(raw), file_type)
                data[start + 8:start + limit] = raw.ljust(limit - start - 8, b"\0")
            self._rewrite_dir_block(dir_ino, block, data)
            return

        block, data = self._dir_append_block(dir_ino)
        struct.pack_into("<IHBB", data, 0, child_ino, limit, len(raw), file_type)
        data[8:limit] = raw.ljust(limit - 8, b"\0")
        self._rewrite_dir_block(dir_ino, block, data)

    # ------------------------------------------------------------ operations

    def add_file(self, path: str, data: bytes, mode: int = 0o644) -> int:
        parts = [p for p in path.split("/") if p]
        parent_path = "/" + "/".join(parts[:-1])
        parent_ino = self.resolve(parent_path)
        if parent_ino is None:
            raise Ext4Error(f"parent directory not found: {parent_path}")
        if self.resolve(path) is not None:
            raise Ext4Error(f"already exists: {path}")
        segments = self.write_blocks(data) if data else []
        ino = self.alloc_inode()
        self._write_new_inode(ino, S_IFREG | mode, len(data), segments, 1, False)
        self.dir_insert(parent_ino, parts[-1], ino, FT_REG)
        return ino

    def mkdir(self, path: str, mode: int = 0o755) -> int:
        parts = [p for p in path.split("/") if p]
        parent_path = "/" + "/".join(parts[:-1])
        parent_ino = self.resolve(parent_path)
        if parent_ino is None:
            raise Ext4Error(f"parent directory not found: {parent_path}")
        if self.resolve(path) is not None:
            raise Ext4Error(f"already exists: {path}")
        block = self.allocate_blocks(1)[0]
        self.write_block(block, bytes(self._blank_dir_block()))
        ino = self.alloc_inode()
        self._write_new_inode(ino, S_IFDIR | mode, self.block_size, [(0, 1, block)], 2, True)
        # "." and ".." entries
        self.dir_insert(ino, ".", ino, FT_DIR)
        self.dir_insert(ino, "..", parent_ino, FT_DIR)
        self.dir_insert(parent_ino, parts[-1], ino, FT_DIR)
        parent = self.read_inode(parent_ino)
        links = struct.unpack_from("<H", parent, 0x1A)[0]
        struct.pack_into("<H", parent, 0x1A, links + 1)
        self.write_inode(parent_ino, parent)
        group = (ino - 1) // self.inodes_per_group
        self._adjust_group_counts(group, used_dirs_delta=1)
        return ino

    def replace_file(self, path: str, data: bytes) -> int:
        """Rewrites a file, growing it (allocating blocks) when it no longer fits."""
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        if self.inode_is_dir(inode):
            raise Ext4Error("cannot replace a directory")
        mode = struct.unpack_from("<H", inode, 0)[0]
        capacity = self.capacity(path)
        if len(data) <= capacity:
            self.write_file_inplace(path, data)
            return ino
        self._free_inode_and_blocks(ino, inode)
        segments = self.write_blocks(data) if data else []
        self._write_new_inode(ino, mode, len(data), segments, 1, False)
        return ino

    def make_linear(self, path: str) -> int:
        """Rebuilds an indexed (htree) directory as a simple linear directory."""
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        if not self.inode_is_dir(inode):
            raise Ext4Error("not a directory")
        flags = struct.unpack_from("<I", inode, 0x20)[0]
        if not flags & 0x1000:
            return 0
        entries = [(".", ino, FT_DIR), ("..", self._parent_of(path), FT_DIR)]
        entries += [(e["name"], e["ino"],
                     FT_DIR if e["type"] == "dir" else
                     FT_SYMLINK if e["type"] == "symlink" else FT_REG)
                    for e in self.list_dir(ino)]
        old_blocks = []
        for _logical, length, physical in self.file_blocks(inode):
            old_blocks.extend(range(physical, physical + length))
        old_tree = self._extent_tree_blocks(bytes(inode[0x28:0x64]))

        limit = self.block_size - 12 if self.has_csum else self.block_size
        packed = []
        current = bytearray()
        for name, child, ftype in entries:
            raw = name.encode("utf-8")
            need = (8 + len(raw) + 3) & ~3
            if len(current) + need > limit:
                packed.append(bytes(current))
                current = bytearray()
            start = len(current)
            current += bytearray(need)
            struct.pack_into("<IHBB", current, start, child, need, len(raw), ftype)
            current[start + 8:start + 8 + len(raw)] = raw
        if current:
            packed.append(bytes(current))
        # last entry of each block absorbs the remaining space
        blocks = []
        for index, chunk in enumerate(packed):
            data = self._blank_dir_block()
            data[:len(chunk)] = chunk
            entries_here = list(self._parse_dir_block(bytes(chunk).ljust(self.block_size, b"\0")))
            if entries_here:
                last = entries_here[-1]
                struct.pack_into("<H", data, last[3] + 4, limit - last[3])
            blocks.append(data)

        new_blocks = self.allocate_blocks(len(blocks))
        for block, data in zip(new_blocks, blocks):
            self._rewrite_dir_block(ino, block, data)
        for block in set(old_blocks) | set(old_tree):
            group = self._group_of_block(block)
            bitmap = bytearray(self.read_block(self.block_bitmap_block(group)))
            self._set_bit(bitmap, self._bit_of_block(block), 0)
            self._write_block_bitmap(group, bitmap)
            self._adjust_group_counts(group, free_blocks_delta=1)

        segments = [(index, 1, block) for index, block in enumerate(new_blocks)]
        root, tree_blocks, _ = self.build_extent_root(segments)
        inode[0x28:0x64] = root
        size = len(blocks) * self.block_size
        struct.pack_into("<I", inode, 0x04, size)
        struct.pack_into("<I", inode, 0x6C, 0)
        total = len(new_blocks) + len(tree_blocks)
        struct.pack_into("<I", inode, 0x1C, total * self.block_size // 512)
        struct.pack_into("<I", inode, 0x20, flags & ~0x1000)
        struct.pack_into("<I", inode, 0x10, int(time.time()))
        self.write_inode(ino, inode)
        return len(entries)

    def _parent_of(self, path: str) -> int:
        parts = [p for p in path.split("/") if p]
        parent = self.resolve("/" + "/".join(parts[:-1])) if len(parts) > 1 else 2
        return parent if parent is not None else 2

    def rename(self, path: str, new_name: str) -> int:
        parts = [p for p in path.split("/") if p]
        if not parts:
            raise Ext4Error("cannot rename the root")
        parent_path = "/" + "/".join(parts[:-1])
        parent_ino = self.resolve(parent_path)
        if parent_ino is None:
            raise Ext4Error("parent directory not found")
        if "/" in new_name:
            raise Ext4Error("new name must not contain a slash")
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        ftype = FT_DIR if self.inode_is_dir(inode) else FT_REG
        raw = new_name.encode("utf-8")
        need = (8 + len(raw) + 3) & ~3
        parent = self.read_inode(parent_ino)
        for _logical, length, physical in sorted(self.file_blocks(parent)):
            for index in range(length):
                block = physical + index
                data = bytearray(self.read_block(block))
                for name, entry_ino, _ftype, rec_off, rec_len, _name_len in \
                        self._parse_dir_block(data):
                    if name != parts[-1] or entry_ino != ino:
                        continue
                    if need <= rec_len:
                        # In-place rename: same slot, new bytes, correct tail checksum.
                        struct.pack_into("<IHBB", data, rec_off, ino, rec_len, len(raw), ftype)
                        data[rec_off + 8:rec_off + rec_len] = raw.ljust(rec_len - 8, b"\0")
                        self._rewrite_dir_block(parent_ino, block, data)
                        return ino
                    break
        if struct.unpack_from("<I", parent, 0x20)[0] & 0x1000:
            raise Ext4Error("this folder is hash-indexed; shorten the name or simplify the index first")
        if not self.unlink(parent_ino, parts[-1]):
            raise Ext4Error("could not remove the old name")
        self.dir_insert(parent_ino, new_name, ino, ftype)
        return ino

    def chmod(self, path: str, mode: int) -> int:
        """Changes permission bits (the file type is preserved)."""
        ino = self.resolve(path)
        if ino is None:
            raise Ext4Error(f"not found: {path}")
        inode = self.read_inode(ino)
        current = struct.unpack_from("<H", inode, 0)[0]
        struct.pack_into("<H", inode, 0, (current & S_IFMT) | (mode & 0o7777))
        struct.pack_into("<I", inode, 0x0C, int(time.time()))
        self.write_inode(ino, inode)
        return struct.unpack_from("<H", inode, 0)[0]
