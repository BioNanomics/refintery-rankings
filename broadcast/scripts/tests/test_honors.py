"""Regression checks for tied latest honors across championship divisions."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_pages import honors_guide


def championship_event(key, division, end_date="2026-05-02"):
    return {
        "key": key,
        "name": f"FIRST Championship · {division} Division",
        "shortName": division,
        "endDate": end_date,
        "type": "championship_division",
        "playoff": None,
        "awards": [],
        "tbaUrl": f"https://www.thebluealliance.com/event/{key}",
    }


def championship_section(result):
    return honors_guide(result).split('<details id="honor-world-championship">', 1)[1].split('</details>', 1)[0]


class HonorsGuideTests(unittest.TestCase):
    def setUp(self):
        self.result = {"standings": [
            {"number": 1501, "name": "Team THRUST", "events": [championship_event("2026arc", "Archimedes")]},
            {"number": 1720, "name": "PhyXTGears", "events": [championship_event("2026dal", "Daly")]},
        ]}

    def test_shared_latest_date_keeps_each_team_with_its_division(self):
        section = championship_section(self.result)
        self.assertIn('Team THRUST (1501)</a> at <a href="https://www.thebluealliance.com/event/2026arc"', section)
        self.assertIn('PhyXTGears (1720)</a> at <a href="https://www.thebluealliance.com/event/2026dal"', section)
        self.assertIn("FIRST Championship · Archimedes Division", section)
        self.assertIn("FIRST Championship · Daly Division", section)

    def test_order_is_stable_and_duplicate_participation_is_not_repeated(self):
        expected = honors_guide(self.result)
        reversed_result = copy.deepcopy(self.result)
        reversed_result["standings"].reverse()
        self.assertEqual(expected, honors_guide(reversed_result))
        duplicated_result = copy.deepcopy(self.result)
        duplicated_result["standings"][0]["events"] *= 2
        duplicated_result["standings"].append(copy.deepcopy(duplicated_result["standings"][0]))
        self.assertEqual(expected, honors_guide(duplicated_result))

    def test_older_recipients_are_removed_when_a_later_date_exists(self):
        self.result["standings"][1]["events"][0]["endDate"] = "2026-05-03"
        section = championship_section(self.result)
        self.assertIn("PhyXTGears (1720)", section)
        self.assertNotIn("Team THRUST (1501)", section)
        self.assertNotIn("Archimedes Division", section)


if __name__ == "__main__":
    unittest.main()
