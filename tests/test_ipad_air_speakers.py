"""The CS42L81 speaker profile sets a usable hardware gain."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
UCM = ROOT / 'system/defaults/usr/share/alsa/ucm2/Orchard'
GAIN = 'cset "name=\'Speaker Playback Volume\' 192"'


class IpadAirSpeakers(unittest.TestCase):
    def test_the_air_and_the_ipad5_set_the_same_speaker_gain(self):
        for name in ('ipad-air/HiFi.conf', 'ipad5/HiFi.conf'):
            with self.subTest(name=name):
                text = (UCM / name).read_text()
                self.assertIn(GAIN, text)
                # Hardware gain stays out of PipeWire's way: no mixer element.
                speaker = text.split('SectionDevice."Speaker"', 1)[1].split('SectionDevice.', 1)[0]
                self.assertNotIn('PlaybackMixerElem', speaker)


if __name__ == '__main__':
    unittest.main()
