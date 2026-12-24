import unittest

from engine.player_page import wtn_title


class WtnTitleTest(unittest.TestCase):
    def test_uses_the_first_name(self):
        self.assertEqual(wtn_title("Nabil Nassri"), "Nabil’s World Tennis Number")
        self.assertEqual(wtn_title("Shi L Oskooi"), "Shi’s World Tennis Number")

    def test_bare_initial_stays_unnamed(self):
        self.assertEqual(wtn_title("A. Merkin-Morokoff"), "World Tennis Number")
        self.assertEqual(wtn_title(""), "World Tennis Number")


if __name__ == "__main__":
    unittest.main()
