"""Write armv7 boot options for a read-only LwVM root with a RAM overlay."""
import argparse
import os
from pathlib import Path
import re
import stat
import struct
import uuid
import zlib


HEADER_BYTES = 4096
SECTOR_BYTES = 512
CHUNKS = 1024
MAGIC = uuid.UUID('6a9088cf-8afd-630a-e351-e24887e0b98b').bytes
LINUX_TYPE = uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes
ARM_COMMAND_LINE_SIZE = 1024  # includes the terminating NUL


def linear_runs(header, partuuid, media_bytes=None):
    """Return merged (logical start, length, physical start) in 512-byte sectors."""
    if len(header) != HEADER_BYTES or header[:16] != MAGIC:
        raise ValueError('Expected a 4096-byte CRC-protected LwVM header')
    media, count, stored_crc = struct.unpack_from('<QII', header, 0x20)
    if zlib.crc32(header[:0x2c] + bytes(4) + header[0x30:]) != stored_crc:
        raise ValueError('LwVM header CRC differs')
    if not 1 <= count <= 8 or media < 2 * HEADER_BYTES * CHUNKS or media % SECTOR_BYTES:
        raise ValueError('Invalid LwVM descriptor count or medium size')
    if media_bytes is not None and media != media_bytes:
        raise ValueError(f'LwVM header medium size {media} differs from backing size {media_bytes}')
    chunk = 1 << ((media - 1) // CHUNKS).bit_length()

    parts = [header[0x200 + i * 0x80:0x280 + i * 0x80] for i in range(count)]
    matches = [i for i, part in enumerate(parts) if part[0x10:0x20] == partuuid.bytes]
    if len(matches) != 1 or not partuuid.int:
        raise ValueError('LwVM root PARTUUID is missing or ambiguous')
    owner, = matches
    part = parts[owner]
    begin, end, attributes = struct.unpack_from('<QQQ', part, 0x20)
    if part[:16] != LINUX_TYPE or attributes:
        raise ValueError('LwVM root must be an unencrypted Linux partition')
    if not begin < end <= media or (begin | end) % SECTOR_BYTES:
        raise ValueError('Invalid LwVM root byte range')

    size = end - begin
    needed = (size + chunk - 1) // chunk
    physical_chunks = {}
    for physical, entry in enumerate(struct.unpack_from('<1024H', header, 0x800)):
        partition, logical = entry >> 12, entry & 0xfff
        if partition == 0xf:
            continue
        if not 0 < physical < media // chunk or partition >= count:
            raise ValueError('Invalid LwVM chunk owner or physical address')
        if partition == owner:
            if logical >= needed or logical in physical_chunks:
                raise ValueError('LwVM root has an out-of-range or duplicate logical chunk')
            physical_chunks[logical] = physical
    if len(physical_chunks) != needed:
        raise ValueError('LwVM root chunk coverage is incomplete')

    runs = []
    for index in range(needed):
        logical = index * chunk
        length = min(chunk, size - logical)
        physical = physical_chunks[index] * chunk
        if runs and runs[-1][2] + runs[-1][1] == physical:
            runs[-1][1] += length
        else:
            runs.append([logical, length, physical])
    return [tuple(value // SECTOR_BYTES for value in run) for run in runs]


def boot_options(header, partuuid, disk='/dev/applesftl0', *, media_bytes=None):
    """Return kernel options for the selected partition, using DISK on the device."""
    if not re.fullmatch(r'/dev/[a-zA-Z0-9_-]+', disk):
        raise ValueError('Expected the backing disk as a simple /dev/ block device path')
    partuuid = uuid.UUID(partuuid)
    table = ','.join(f'{start} {length} linear {disk} {offset}'
                     for start, length, offset in linear_runs(header, partuuid, media_bytes))
    options = (f'root=PARTUUID={partuuid} ro orchard.root=dm orchard.overlay=tmpfs '
               f'orchard.lwvm_crc={header[0x2c:0x30].hex()} '
               f'dm-mod.create="orchard-root,orchard-lwvm-{partuuid},,ro,{table}"')
    if len(options) >= ARM_COMMAND_LINE_SIZE:
        raise ValueError('LwVM mapping does not fit in the armv7 kernel command line')
    return options


def read_header(path):
    """Read a header dump or the start of a disk image/block device, with its size if known."""
    with path.open('rb') as source:
        info = os.fstat(source.fileno())
        media_bytes = None
        if stat.S_ISBLK(info.st_mode):
            media_bytes = source.seek(0, os.SEEK_END)
            source.seek(0)
        elif stat.S_ISREG(info.st_mode) and info.st_size != HEADER_BYTES:
            media_bytes = info.st_size
        return source.read(HEADER_BYTES), media_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('header', type=Path, help='4096-byte LwVM header (primary or copy), disk image or block device')
    parser.add_argument('partuuid', help='Linux partition GUID')
    parser.add_argument('--disk', default='/dev/applesftl0', help='backing disk path on the device')
    args = parser.parse_args()
    try:
        header, media_bytes = read_header(args.header)
        print(boot_options(header, args.partuuid, args.disk, media_bytes=media_bytes))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
