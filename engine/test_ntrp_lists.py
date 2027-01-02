import json, os, tempfile, unittest

from engine.ntrp_lists import list_files


class ListFilesTest(unittest.TestCase):
    def test_states_then_sections_and_no_lookups(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ["ntrp_va_2027.json", "ntrp_midatl_2027.json", "ntrp_lookups_2027.json",
                      "ntrp_nv_2027_computer.json", "ntrp_co_2026.json", "ntrp_socal_2027.json"]:
                open(os.path.join(d, n), "w").write(json.dumps([]))
            got = [(y, c) for _, y, c in list_files(data_dir=d)]
            self.assertEqual(got, [(2026, "co"), (2027, "va"), (2027, "midatl"), (2027, "socal")])
            self.assertEqual([c for _, _, c in list_files(2027, d)], ["va", "midatl", "socal"])


if __name__ == "__main__":
    unittest.main()
