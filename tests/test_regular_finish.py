import unittest

from workoutbridge.calendar import Event
from workoutbridge.cli import review_item
from workoutbridge.parser import parse
from workoutbridge.prescriptions import normalize_finalsurge


class RegularFinishTests(unittest.TestCase):
    def workout(self, body, policy="athlete_preferences", total=12):
        event = Event(
            "synthetic",
            "finish",
            "",
            "2030-01-10",
            f"Run: {total} miles",
            f"Workout: Run\nPlanned: {total} mi\n\n{body}",
        )
        return normalize_finalsurge(event, coaching_policy=policy)

    def test_regular_miles_followed_by_a_paced_finish(self):
        event = self.workout("Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace")
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        first, last = draft.steps
        self.assertAlmostEqual(first.duration, 9 * 1609.344)
        self.assertIn("regular", first.note)
        self.assertIsNone(first.speed_min)
        self.assertAlmostEqual(last.duration, 3 * 1609.344)
        self.assertAlmostEqual(last.speed_min, 1609.344 / 455)
        self.assertAlmostEqual(last.speed_max, 1609.344 / 440)
        self.assertIn("7:35 -> 7:20", last.note)
        for profile in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(profile, event))

    def test_plan_and_title_must_agree(self):
        body = "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace"
        for metadata in ("Planned: 11 mi", "Planned: 12 km", "", "Planned: 12 mi\nPlanned: 13 mi"):
            event = Event(
                "test",
                "finish",
                "",
                "2030-01-10",
                "Run: 12 miles",
                f"Workout: Run\n{metadata}\n{body}",
            )
            self.assertTrue(parse(normalize_finalsurge(event).prescription).unresolved)

    def test_inconsistent_or_incomplete_finishes_need_review(self):
        for text in (
            "Run 12 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace",
            "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace then strides",
            "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace/km",
            "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:55 pace",
            "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace or rest",
            "Run 9 regular miles\nlast 3 km @ 7:35 pace down to 7:20 pace",
        ):
            with self.subTest(text=text):
                self.assertTrue(parse(self.workout(text).prescription).unresolved)
        self.assertTrue(
            parse(
                self.workout(
                    "Run 9 regular miles\nlast 3 miles @ 7:35 pace down to 7:20 pace", "strict"
                ).prescription
            ).unresolved
        )
