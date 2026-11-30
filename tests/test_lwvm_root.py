"""Scattered LwVM boot options and the shared initrd's overlay mount sequence."""
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
import zlib

from test_cascadia_loader import PROFILE, cascadia, kernel, loader, tree
from orchard import lwvm_root


HERE = Path(__file__).resolve().parent
# The measured 16 GB P105 header after installing the third partition. Only
# the medium and non-Linux partition UUIDs were replaced and the CRC updated.
FIXTURE = HERE / 'fixtures/p105-scattered-lwvm.bin'
PARTUUID = uuid.UUID('1746a46a-ffc1-4a28-844f-0b168b79185f')
SECTORS_PER_CHUNK = 32768
RUNS = [(0, 19529728, 8978432), (19529728, 163840, 30048256), (19693568, 532840, 30474240)]
MEDIA = 16_000_000_000
INIT = (HERE.parent / 'boot/initramfs/root/init').read_text()


def init_function(name):
    return re.search(rf'^{name}\(\) \{{.*?^\}}', INIT, re.M | re.S).group(0)


def update_crc(header):
    struct.pack_into('<I', header, 0x2c, 0)
    struct.pack_into('<I', header, 0x2c, zlib.crc32(header))


class BootOptions(unittest.TestCase):
    def setUp(self):
        self.header = bytearray(FIXTURE.read_bytes())

    def change_chunk(self, physical, value):
        struct.pack_into('<H', self.header, 0x800 + 2 * physical, value)
        update_crc(self.header)

    def test_real_header_matches_the_three_runs_that_booted(self):
        self.assertEqual(lwvm_root.linear_runs(self.header, PARTUUID), RUNS)

    def test_chunk_order_is_logical_even_if_the_first_two_chunks_are_swapped_on_disk(self):
        first = RUNS[0][2] // SECTORS_PER_CHUNK
        self.change_chunk(first, 0x2001)
        self.change_chunk(first + 1, 0x2000)
        self.assertEqual(lwvm_root.linear_runs(self.header, PARTUUID), [
            (0, SECTORS_PER_CHUNK, RUNS[0][2] + SECTORS_PER_CHUNK),
            (SECTORS_PER_CHUNK, SECTORS_PER_CHUNK, RUNS[0][2]),
            (2 * SECTORS_PER_CHUNK, RUNS[0][1] - 2 * SECTORS_PER_CHUNK, RUNS[0][2] + 2 * SECTORS_PER_CHUNK),
            *RUNS[1:],
        ])

    def test_missing_and_duplicated_chunks_are_rejected(self):
        first = RUNS[0][2] // SECTORS_PER_CHUNK
        self.change_chunk(first, 0xf111)
        with self.assertRaisesRegex(ValueError, 'coverage is incomplete'):
            lwvm_root.linear_runs(self.header, PARTUUID)
        self.change_chunk(first, 0x2001)
        with self.assertRaisesRegex(ValueError, 'duplicate logical chunk'):
            lwvm_root.linear_runs(self.header, PARTUUID)

    def test_chunk_zero_and_chunks_past_the_end_of_the_disk_are_rejected(self):
        for physical in (0, MEDIA // (SECTORS_PER_CHUNK * 512), 1023):
            with self.subTest(physical=physical):
                self.change_chunk(physical, 0x2000)
                with self.assertRaisesRegex(ValueError, 'physical address'):
                    lwvm_root.linear_runs(self.header, PARTUUID)
                self.header[:] = FIXTURE.read_bytes()

    def test_last_full_physical_chunk_is_accepted(self):
        first = RUNS[0][2] // SECTORS_PER_CHUNK
        last = MEDIA // (SECTORS_PER_CHUNK * 512) - 1
        self.assertEqual(last, 952)
        self.change_chunk(first, 0xf111)
        self.change_chunk(last, 0x2000)
        self.assertEqual(lwvm_root.linear_runs(self.header, PARTUUID), [
            (0, SECTORS_PER_CHUNK, last * SECTORS_PER_CHUNK),
            (SECTORS_PER_CHUNK, RUNS[0][1] - SECTORS_PER_CHUNK, RUNS[0][2] + SECTORS_PER_CHUNK),
            *RUNS[1:],
        ])

    def test_data_partitions_and_unknown_root_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'unencrypted Linux partition'):
            lwvm_root.linear_runs(self.header, uuid.UUID('00000000-0000-4000-8000-000000000003'))
        with self.assertRaisesRegex(ValueError, 'PARTUUID is missing'):
            lwvm_root.linear_runs(self.header, uuid.UUID(int=4))

    def test_linux_partition_with_nonzero_attributes_is_rejected(self):
        struct.pack_into('<Q', self.header, 0x300 + 0x30, 1)
        update_crc(self.header)
        with self.assertRaisesRegex(ValueError, 'unencrypted Linux partition'):
            lwvm_root.linear_runs(self.header, PARTUUID)

    def test_a_power_of_two_medium_does_not_double_the_chunk_size(self):
        struct.pack_into('<Q', self.header, 0x20, 16 * 1024**3)
        update_crc(self.header)
        self.assertEqual(lwvm_root.linear_runs(self.header, PARTUUID), RUNS)

    def test_crc_and_header_length_are_checked(self):
        self.header[0x800] ^= 1
        with self.assertRaisesRegex(ValueError, 'CRC differs'):
            lwvm_root.linear_runs(self.header, PARTUUID)
        with self.assertRaisesRegex(ValueError, '4096-byte'):
            lwvm_root.linear_runs(self.header[:-1], PARTUUID)

    def test_fragmentation_beyond_the_arm_command_line_limit_is_rejected(self):
        first = RUNS[0][2] // SECTORS_PER_CHUNK
        for index in range(0, 40, 2):
            self.change_chunk(first + index, 0x2000 | (index + 1))
            self.change_chunk(first + index + 1, 0x2000 | index)
        with self.assertRaisesRegex(ValueError, 'does not fit'):
            lwvm_root.boot_options(self.header, str(PARTUUID))

    def test_command_output_reaches_the_cascadia_tree_verbatim(self):
        output = subprocess.run([sys.executable, lwvm_root.__file__, str(FIXTURE), str(PARTUUID).upper()],
                                check=True, capture_output=True, text=True, timeout=10).stdout.rstrip('\n')
        self.assertEqual(
            output,
            f'root=PARTUUID={PARTUUID} ro orchard.root=dm orchard.overlay=tmpfs '
            f'orchard.lwvm_crc={self.header[0x2c:0x30].hex()} '
            f'dm-mod.create="orchard-root,orchard-lwvm-{PARTUUID},,ro,'
            '0 19529728 linear /dev/applesftl0 8978432,19529728 163840 linear /dev/applesftl0 30048256,'
            '19693568 532840 linear /dev/applesftl0 30474240"',
        )
        image, _ = cascadia.assemble(loader(), kernel(), cascadia.write_fdt(tree()), b'initrd', PROFILE,
                                     bootargs=output)
        config = cascadia.configuration(image)
        dtb = image[config['dtb_offset']:config['dtb_offset'] + config['dtb_size']]
        self.assertEqual(cascadia.board_bootargs(dtb), output)

    def test_disk_image_checks_the_actual_size_and_header_dump_needs_no_size(self):
        self.assertEqual(lwvm_root.read_header(FIXTURE), (self.header, None))
        with tempfile.TemporaryDirectory() as directory:
            disk = Path(directory) / 'disk'
            with disk.open('wb') as image:
                image.write(self.header)
                image.truncate(MEDIA)
            header, size = lwvm_root.read_header(disk)
            self.assertEqual(size, MEDIA)
            self.assertEqual(lwvm_root.linear_runs(header, PARTUUID, size), RUNS)
            with disk.open('r+b') as image:
                image.truncate(MEDIA - 512)
            header, size = lwvm_root.read_header(disk)
            with self.assertRaisesRegex(ValueError, 'differs from backing size'):
                lwvm_root.boot_options(header, str(PARTUUID), media_bytes=size)


class MappingGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Use BusyBox's shell and applets, as the installed initrd does."""
        applets = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cache = Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'orchard/components'
        candidates = sorted(cache.glob('recovery-tools-arm/*/busybox'))
        if native := shutil.which('busybox'):
            candidates.append(Path(native))
        required = {'sh', 'cat', 'dd', 'gzip', 'head', 'mktemp', 'od', 'rm', 'tail', 'tr', 'wc'}
        for busybox in candidates:
            try:
                listed = subprocess.run([busybox, '--list'], capture_output=True, text=True, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if listed.returncode or not required.issubset(listed.stdout.splitlines()):
                continue
            for name in required:
                (applets / name).symlink_to(busybox.resolve())
            cls.shell = [busybox, 'sh', '-c']
            cls.env = {**os.environ, 'PATH': str(applets)}
            return
        raise unittest.SkipTest('need runnable BusyBox with initrd applets (Orchard armv7 cache or PATH)')

    def check_mapping(self, primary, backup, expected):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            backing = root / 'sys/class/block/dm-3/slaves/applesftl0'
            backing.mkdir(parents=True)
            (backing / 'size').write_text(f'{MEDIA // 512}\n')
            (root / 'dev').mkdir()
            # As in the initrd, /newroot does not exist yet: mount_root makes it later.
            with (root / 'dev/applesftl0').open('wb') as disk:
                disk.write(primary)
                if backup:
                    disk.seek(SECTORS_PER_CHUNK * 512 - 4096)
                    disk.write(backup)
            functions = '\n'.join(init_function(name) for name in
                                  ('lwvm_header_crc', 'lwvm_disk_crc', 'check_lwvm_mapping'))
            functions = re.sub(r'/(sys|dev|newroot)/', lambda match: str(root) + match.group(), functions)
            script = functions + '\nstop() { echo "$1" >&2; exit 1; }\ncheck_lwvm_mapping\n'
            result = subprocess.run([*self.shell, f'device=/dev/dm-3 lwvm_crc=$1\n{script}', 'sh', expected],
                                    env=self.env, capture_output=True, text=True, timeout=10)
            self.assertEqual([path.name for path in (root / 'dev').glob('.lwvm*')], [],
                             'the check left a temporary file behind')
            self.assertFalse((root / 'newroot').exists(), 'the check must not need /newroot')
            return result

    def test_matching_primary_or_valid_backup_accepts_the_boot_options(self):
        header = FIXTURE.read_bytes()
        damaged = bytearray(header)
        damaged[-1] ^= 1
        wrong_size = bytearray(header)
        struct.pack_into('<Q', wrong_size, 0x20, MEDIA - 512)
        update_crc(wrong_size)
        expected = header[0x2c:0x30].hex()
        for primary, backup in ((header, None), (damaged, header), (wrong_size, header)):
            result = self.check_mapping(primary, backup, expected)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_valid_primary_takes_precedence_over_a_matching_stale_backup(self):
        header = FIXTURE.read_bytes()
        newer = bytearray(header)
        newer[-1] ^= 1
        update_crc(newer)
        result = self.check_mapping(newer, header, header[0x2c:0x30].hex())
        self.assertEqual(result.returncode, 1)
        self.assertIn('LwVM header CRC mismatch', result.stderr)

    def test_damaged_primary_and_missing_backup_are_rejected(self):
        header = bytearray(FIXTURE.read_bytes())
        header[-1] ^= 1
        result = self.check_mapping(header, None, header[0x2c:0x30].hex())
        self.assertEqual(result.returncode, 1)
        self.assertIn('could not read a valid LwVM header', result.stderr)

    def test_mapper_timeout_attempts_acm_rescue_before_falling_back_to_console(self):
        wait_loop = INIT[INIT.index('description="partition'):INIT.index('\n[ -z "$mapped_root" ] || check_lwvm_mapping')]
        # Use a shell function for the unavailable gadget so no USB is touched.
        script = '\n'.join([
            'mapped_root=1 root=test',
            'dm_root() { :; }',
            'sleep() { :; }',
            'usb_gadget() { echo "gadget $1"; return 1; }',
            init_function('stop'),
            wait_loop,
        ])
        result = subprocess.run([*self.shell, script], stdin=subprocess.DEVNULL,
                                env=self.env, capture_output=True, text=True, timeout=10)
        self.assertIn('no read-only device-mapper root test after 30 s\n'
                      'gadget rescue\norchard initrd: USB serial rescue is unavailable.\n'
                      'Starting a shell on the console', result.stdout)


class MountRoot(unittest.TestCase):
    def mount_commands(self, overlay, fail_at=''):
        function = init_function('mount_root')
        mocks = '''
        mkdir() { :; }
        mount() {
            printf 'mount %s\\n' "$*"
            for target do :; done
            [ "$target" != "$fail" ]
        }
        stop() { printf '%s\\n' "$1" >&2; exit 1; }
        '''
        script = f'device=/dev/dm-3 mode=rw flags=relatime,rw fstype=ext4 overlay=$1 fail=$2\n{mocks}\n{function}\nmount_root'
        return subprocess.run(['sh', '-c', script, 'sh', overlay, fail_at],
                              capture_output=True, text=True, timeout=10)

    def test_normal_root_uses_the_existing_rw_mount(self):
        result = self.mount_commands('')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'mount -t ext4 -o rw,relatime,rw /dev/dm-3 /newroot\n')

    def test_overlay_forces_a_read_only_lower_mount(self):
        result = self.mount_commands('1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            'mount -t ext4 -o relatime,rw,ro /dev/dm-3 /root-lower',
            'mount -t tmpfs -o mode=0755,size=40% tmpfs /root-overlay',
            'mount -t overlay -o lowerdir=/root-lower,upperdir=/root-overlay/upper,workdir=/root-overlay/work overlay /newroot',
        ])

    def test_lower_mount_failure_never_proceeds_to_overlay(self):
        result = self.mount_commands('1', '/root-lower')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, 'could not mount /dev/dm-3 read-only\n')
        self.assertEqual(len(result.stdout.splitlines()), 1)
