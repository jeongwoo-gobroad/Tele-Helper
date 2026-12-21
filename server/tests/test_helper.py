import unittest
import unicodedata

from tele.helper import helper_name, with_particle


class HelperNameTests(unittest.TestCase):
    def test_public_default_and_invalid_input(self):
        self.assertEqual(helper_name({}), "가족")
        for name in ("", "  ", "가나다라마바사", "가\n족", "<이름>", "name@"):
            with self.subTest(name=name):
                self.assertEqual(helper_name({"TELE_HELPER_NAME": name}), "가족")

    def test_normalizes_short_names(self):
        for name in ("딸", "작은 아들", "Min Su", "가나다라마바"):
            raw = " " + unicodedata.normalize("NFD", name) + " "
            self.assertEqual(helper_name({"TELE_HELPER_NAME": raw}), name)

    def test_korean_particles(self):
        for name, subject, companion in (("가족", "가족이", "가족과"), ("누나", "누나가", "누나와")):
            self.assertEqual(with_particle(name, "이/가"), subject)
            self.assertEqual(with_particle(name, "과/와"), companion)
