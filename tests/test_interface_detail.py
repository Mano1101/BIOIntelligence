import unittest
from biointel import core_structtools as stt


class InterfaceDetailValidationTests(unittest.TestCase):
    def test_same_chain_rejected(self):
        with self.assertRaisesRegex(ValueError, "different chains"):
            stt.detailed_interface_contacts("", "A", "A")

    def test_invalid_cutoff_rejected_before_structure_load(self):
        with self.assertRaisesRegex(ValueError, "Cutoffs"):
            stt.detailed_interface_contacts("", "A", "B", cutoff=0)

    def test_polar_cutoff_cannot_exceed_main_cutoff(self):
        with self.assertRaisesRegex(ValueError, "Cutoffs"):
            stt.detailed_interface_contacts("", "A", "B", cutoff=4, polar_cutoff=5)


if __name__ == "__main__":
    unittest.main()
