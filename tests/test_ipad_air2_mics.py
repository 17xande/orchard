"""The iPad Air 2's microphone card has a UCM profile with a usable gain."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
UCM = ROOT / 'system/defaults/usr/share/alsa/ucm2'
CARD = UCM / 'conf.d/simple-card/iPad Air 2 Microphones.conf'
PROFILE = UCM / 'Orchard/ipad-air2/Microphones.conf'


class IpadAir2Mics(unittest.TestCase):
    def test_the_card_file_points_at_the_microphone_profile(self):
        text = CARD.read_text()
        self.assertIn('File "/Orchard/ipad-air2/Microphones.conf"', text)
        # The speaker profile in the same directory belongs to "J81 Speakers".
        self.assertNotIn('ipad-air2/HiFi.conf"', text)

    def test_the_profile_records_at_plus_32_db(self):
        text = PROFILE.read_text()
        mic = text.split('SectionDevice."Mic"', 1)[1]
        self.assertIn('cset "name=\'Capture Volume\' 128"', mic)
        self.assertIn('cset "name=\'Capture Switch\' on"', mic)
        self.assertIn('CapturePCM "hw:${CardId},0"', mic)
        # A capture-only card: no playback device in this profile.
        self.assertNotIn('PlaybackPCM', text)


if __name__ == '__main__':
    unittest.main()
