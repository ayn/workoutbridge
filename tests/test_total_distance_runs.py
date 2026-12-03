import unittest

from workoutbridge.calendar import Event
from workoutbridge.cli import review_item
from workoutbridge.parser import parse
from workoutbridge.prescriptions import normalize_workout


class TotalDistanceRunTests(unittest.TestCase):
    def event(self, text):
        return Event("synthetic", "total", "", "2030-03-01", text, "")

    def test_with_intervals_uses_approved_lap_bookends_and_preserves_total(self):
        text = "10 miles easy with 6 x 20 seconds fast/2 min easy"
        self.assertTrue(
            parse(
                normalize_workout(self.event(text), coaching_policy="strict").prescription
            ).unresolved
        )
        event = normalize_workout(self.event(text), coaching_policy="cj")
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        self.assertEqual(len(draft.steps), 3)
        warm, group, cool = draft.steps
        self.assertEqual((warm.kind, cool.kind), ("warm_up", "cool_down"))
        self.assertEqual((warm.unit, cool.unit), ("lap_button", "lap_button"))
        self.assertEqual(group.count, 6)
        self.assertEqual([s.duration for s in group.steps], [20, 120])
        self.assertIn("10 miles total", warm.note)
        self.assertIn("Finish 10 miles total", cool.note)
        self.assertIn("Added Lap", event.description)
        for profile in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(profile, event))

    def test_metric_and_range_totals_keep_original_range_in_bookend_notes(self):
        text = "8-10 km easy including 4 x 30 seconds hard/90 seconds easy"
        draft = parse(normalize_workout(self.event(text), coaching_policy="cj").prescription)
        self.assertFalse(draft.unresolved)
        for bookend in (draft.steps[0], draft.steps[-1]):
            self.assertIn("10 km total", bookend.note)
            self.assertIn("8-10 km", bookend.note)

    def test_total_run_ends_pickup_set_with_one_qualitative_effort(self):
        event = normalize_workout(
            self.event(
                "8 miles easy with 3 x 25 seconds fast/90 sec easy and 2 min around 1-hour effort"
            )
        )
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        warm, group, finish, cool = draft.steps
        self.assertEqual((warm.unit, cool.unit), ("lap_button", "lap_button"))
        self.assertEqual(group.count, 3)
        self.assertEqual([step.duration for step in group.steps], [25, 90])
        self.assertEqual(finish.duration, 120)
        self.assertIn("around 1-hour effort", finish.note)
        self.assertIsNone(finish.speed_min)
        self.assertIn("Finish 8 miles total", cool.note)
        for account in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(account, event))

    def test_paced_finish_splits_the_total_without_adding_mileage(self):
        event = normalize_workout(self.event("Run: 12 miles last 2.5 miles @ 7:10 pace"))
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        first, finish = draft.steps
        self.assertAlmostEqual(first.duration / 1609.344, 9.5)
        self.assertAlmostEqual(finish.duration / 1609.344, 2.5)
        self.assertAlmostEqual(finish.speed_min, 1609.344 / 430)
        self.assertEqual(finish.speed_min, finish.speed_max)
        for account in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(account, event))
        for text in ("3 miles last 4 miles @ 7:10 pace", "7 km last 2 miles @ 7:10 pace"):
            with self.subTest(text=text):
                self.assertTrue(parse(normalize_workout(self.event(text)).prescription).unresolved)

    def test_alternating_half_miles_preserve_qualitative_efforts(self):
        event = normalize_workout(
            self.event("Run: 4 miles + 3 x (1/2 mile at mod effort/1/2 regular run pace)")
        )
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        base, transition, group = draft.steps
        self.assertAlmostEqual(base.duration / 1609.344, 4)
        self.assertEqual(transition.unit, "lap_button")
        self.assertEqual(group.count, 3)
        self.assertEqual([step.duration for step in group.steps], [804.672, 804.672])
        self.assertIn("moderate", group.steps[0].note)
        self.assertIn("regular run pace", group.steps[1].note)
        self.assertTrue(all(step.speed_min is None for step in group.steps))
        for account in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(account, event))

    def test_unknown_inner_instructions_explicit_bookends_and_recovery_opt_out_stay_blocked(self):
        for text in (
            "10 miles easy with 6 x 20 seconds fast/choose recovery",
            "Warm up 1 mile; 10 miles easy with 6 x 20 seconds fast/2 min easy",
            "10 miles easy with 6 x 20 seconds fast/2 min easy and more intervals",
            "10 miles easy with 4 x 3 mi at 6:30-6:40/mi with 90 sec rest recovery",
            "5 km easy with Run 30 min at 3:00-3:10/km",
        ):
            self.assertTrue(
                parse(
                    normalize_workout(self.event(text), coaching_policy="cj").prescription
                ).unresolved
            )
        self.assertTrue(
            parse(
                normalize_workout(
                    self.event("10 miles easy with 4 x 20 second hills"),
                    coaching_policy="cj",
                    recovery_choice="review",
                ).prescription
            ).unresolved
        )

    def test_terrain_on_total_run_is_retained_in_the_bookend_notes(self):
        event = normalize_workout(
            self.event("10 miles easy on trails with 4 x 20 seconds fast/2 min easy"),
            coaching_policy="cj",
        )
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        for bookend in (draft.steps[0], draft.steps[-1]):
            self.assertIn("on trails", bookend.note)
