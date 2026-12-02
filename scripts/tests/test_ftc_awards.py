"""Offline regression checks for FTCScout parent/division award summaries."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capture_ftc_history import award_entry, normalize_team_awards, unique_season_awards


def award(kind, placement=3, division=None):
    return award_entry({"type": kind, "placement": placement, "divisionName": division})


def event(code, awards, division_of=None, division=None):
    return {
        "eventCode": code,
        "name": f"Premier - {division} Division" if division else "Premier",
        "divisionOf": division_of,
        "awards": awards,
    }


def team(*season_events):
    return {
        "seasons": [
            {"season": season, "events": events, "totals": {"awards": -1}}
            for season, events in season_events
        ],
        "allTime": {},
    }


class AwardNormalizationTests(unittest.TestCase):
    def test_parent_child_win_is_one_honor_but_overall_win_is_separate(self):
        events = [
            event("P", [award("Winner"), award("DivisionWinner", division="Croft")]),
            event("PC", [award("Winner")], "P", "Croft"),
        ]
        source_events = copy.deepcopy(events)
        result = normalize_team_awards(team((2025, events)))
        self.assertEqual(result["seasons"][0]["totals"]["awards"], 2)
        self.assertEqual(result["allTime"]["totalAwards"], 2)
        self.assertEqual(result["allTime"]["eventWins"], 1)
        self.assertEqual(result["allTime"]["divisionWins"], 1)
        self.assertEqual(events, source_events)
        self.assertEqual([a["type"] for a in result["allTime"]["awards"]],
                         ["Winner", "DivisionWinner"])

    def test_finalist_deduplication_is_independent_of_event_order(self):
        events = [
            event("PC", [award("Finalist")], "P", "Croft"),
            event("P", [award("Finalist"), award("DivisionFinalist", division="Croft")]),
        ]
        awards = unique_season_awards(2025, events)
        self.assertEqual(len(awards), 2)
        self.assertEqual({a["type"] for a in awards}, {"Finalist", "DivisionFinalist"})
        self.assertTrue(all(a["eventCode"] == "P" for a in awards))

    def test_distinct_divisions_and_placements_are_preserved(self):
        events = [
            event("P", [award("DivisionWinner", division="Croft"),
                        award("DivisionWinner", division="Edison")]),
            event("PC", [award("Winner"), award("Winner", placement=2)], "P", "Croft"),
            event("PE", [award("Winner")], "P", "Edison"),
        ]
        result = normalize_team_awards(team((2025, events)))
        self.assertEqual(result["allTime"]["totalAwards"], 3)
        self.assertEqual(result["allTime"]["divisionWins"], 3)

    def test_seasons_and_competitions_have_separate_honors(self):
        events = [
            event("P", [award("DivisionWinner", division="Croft")]),
            event("PC", [award("Winner")], "P", "Croft"),
            event("Q", [award("DivisionWinner", division="Croft")]),
            event("QC", [award("Winner")], "Q", "Croft"),
        ]
        result = normalize_team_awards(team((2024, events), (2025, events)))
        self.assertEqual([s["totals"]["awards"] for s in result["seasons"]], [2, 2])
        self.assertEqual(result["allTime"]["totalAwards"], 4)
        self.assertEqual(result["allTime"]["divisionWins"], 4)

    def test_unidentified_parent_division_does_not_merge_with_child(self):
        events = [
            event("P", [award("DivisionWinner")]),
            event("PC", [award("Winner")], "P", "Croft"),
        ]
        self.assertEqual(len(unique_season_awards(2025, events)), 2)

    def test_ordinary_awards_are_unchanged_and_normalization_is_idempotent(self):
        result = team((2025, [event("P", [award("Inspire", 1), award("Think", 2)])]))
        normalize_team_awards(result)
        self.assertEqual(result["allTime"]["totalAwards"], 2)
        self.assertEqual(result["allTime"]["inspireAwards"], 1)
        self.assertEqual(normalize_team_awards(copy.deepcopy(result)), result)


if __name__ == "__main__":
    unittest.main()
