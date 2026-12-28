"""CRC32C (Castagnoli), the checksum ext4 metadata uses.

No final inversion and a caller-supplied seed: that is exactly what e2fsprogs'
`ext2fs_crc32c_le` does, so the values here match the kernel's expectations.
"""

_POLY = 0x82F63B78
_TABLE = None


def _table():
    global _TABLE
    if _TABLE is None:
        table = []
        for index in range(256):
            crc = index
            for _ in range(8):
                crc = (crc >> 1) ^ (_POLY if crc & 1 else 0)
            table.append(crc)
        _TABLE = table
    return _TABLE


def crc32c(seed: int, data: bytes) -> int:
    """Seed is used as-is (ext4 passes 0xFFFFFFFF); no final xor."""
    table = _table()
    crc = seed & 0xFFFFFFFF
    for byte in data:
        crc = table[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return crc & 0xFFFFFFFF
