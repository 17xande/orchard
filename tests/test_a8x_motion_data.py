"""The iPad Air 2's motion sensors: the M8 firmware recipe and the catalog agree.

The J81 and J82 (t7001-j8*) have their accelerometer, gyroscope and compass
behind the M8 motion coprocessor on UART8, which the kernel's apple-oscar
driver boots with lib/firmware/apple/t7001-oscar.bin, the board's
coremotion-oscar2-ipad5b.image from the restore image.
"""
import json
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIRMWARE = 'lib/firmware/apple/t7001-oscar.bin'
INPUT = 'coremotion-oscar2-ipad5b.image'
SHA256 = '0632ab469645a70135958d9b214d6138dee6764a700263989fc302dd5b8300c5'
SOURCE = 'usr/standalone/firmware/oscar/coremotion-oscar2-ipad5b.image'


def air2_ipads():
    for path in sorted(ROOT.glob('devices/*/device.toml')):
        described = tomllib.loads(path.read_text())
        if described.get('kernel', {}).get('dtb', '').startswith('t7001-j8'):
            yield path.parent.name, described


class A8XMotionData(unittest.TestCase):
    def test_there_are_air2_ipads(self):
        self.assertEqual([board for board, _ in air2_ipads()], ['j81', 'j82'])

    def test_every_air2_installs_the_m8_firmware(self):
        for board, _ in air2_ipads():
            with self.subTest(board=board):
                recipe = json.loads((ROOT / 'devices' / board / 'firmware.json').read_text())
                outputs = [o for o in recipe['outputs'] if o['destination'] == FIRMWARE]
                self.assertEqual(len(outputs), 1)
                self.assertEqual(outputs[0]['sha256'], SHA256)
                self.assertEqual(outputs[0]['steps'], [{'step': 'copy@1', 'input': INPUT}])
                self.assertEqual(recipe['inputs'][INPUT], {'ipsw': {'rootfs': SOURCE}, 'sha256': SHA256})

    def test_every_air2_states_its_motion_sensors(self):
        for board, described in air2_ipads():
            with self.subTest(board=board):
                for feature in ('accelerometer', 'gyroscope'):
                    self.assertIn(described['features'][feature], ('working', 'untested'))


if __name__ == '__main__':
    unittest.main()
