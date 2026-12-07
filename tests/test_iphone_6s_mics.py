"""The iPhone 6s microphone profile boosts the built-in mics by a fixed +26 dB."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
UCM2 = ROOT / 'system/defaults/usr/share/alsa/ucm2'
CARD = UCM2 / 'conf.d/simple-card/iPhone Headphones.conf'
VERB = UCM2 / 'Orchard/iphone-6s/HiFi.conf'


def number(text, key):
    return float(re.search(rf'^\s*{key}\s+(-?[0-9.]+)\s*$', text, re.M).group(1))


class Iphone6sMics(unittest.TestCase):
    def test_the_card_file_points_at_the_profile(self):
        self.assertIn('File "/Orchard/iphone-6s/HiFi.conf"', CARD.read_text())

    def test_the_softvol_starts_at_its_maximum(self):
        text = VERB.read_text()
        self.assertIn('type softvol', text)
        min_db, max_db = number(text, 'min_dB'), number(text, 'max_dB')
        steps = int(number(text, 'resolution')) - 1
        self.assertEqual(max_db, 26.0)
        # alsa-lib wants min_dB < 0. A new softvol control starts at its 0 dB
        # step, or at its maximum when it has none: the 0 dB index must round
        # down to 0 (pcm_softvol.c, zero_dB_val).
        self.assertLess(min_db, 0)
        self.assertEqual(int(min_db / (min_db - max_db) * steps), 0)
        # more than two steps, or softvol is a plain on/off switch at 0 dB
        self.assertGreater(steps, 1)

    def test_pipewire_records_through_the_boost_and_leaves_it_alone(self):
        text = VERB.read_text()
        self.assertIn('CapturePCM "iphone6s_mic:${CardId}"', text)
        self.assertIn('pcm.iphone6s_mic', text)
        device = text.split('SectionDevice."Mic"', 1)[1]
        self.assertNotIn('CaptureMixerElem', device)


if __name__ == '__main__':
    unittest.main()
