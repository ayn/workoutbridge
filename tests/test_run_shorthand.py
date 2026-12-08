import unittest

from workoutbridge.calendar import Event
from workoutbridge.cli import review_item
from workoutbridge.coros import workout_payload as coros_payload
from workoutbridge.garmin import workout_payload as garmin_payload
from workoutbridge.parser import Repeat, Step, parse
from workoutbridge.prescriptions import normalize_finalsurge, normalize_workout


class RunShorthandTests(unittest.TestCase):
    def event(self, title, description=""):
        return Event("synthetic", "run-shorthand", "", "2030-02-01", title, description)

    def test_uphill_sprints_keep_final_recovery_and_transition(self):
        for normalize in (normalize_workout, normalize_finalsurge):
            for text in (
                "8 miles + 5x 12s uphill sprints",
                "8 miles + 5 × 12 seconds uphill sprints",
            ):
                original = self.event("Run: " + text)
                normalized = normalize(original)
                draft = parse(normalized.prescription)
                self.assertFalse(draft.unresolved)
                self.assertEqual(
                    draft.steps,
                    (
                        Step("run", 8 * 1609.344, "meters", display_unit="mi"),
                        Step("run", None, "lap_button"),
                        Repeat(
                            5,
                            (
                                Step("run", 12, "seconds", note="uphill sprint"),
                                Step("rest", None, "lap_button"),
                            ),
                            skip_last_recovery=False,
                        ),
                    ),
                )
                self.assertIn(original.title, normalized.description)
                garmin = garmin_payload(original.title, normalized.description, draft)
                group = garmin["workoutSegments"][0]["workoutSteps"][2]
                self.assertFalse(group["skipLastRestStep"])
                self.assertEqual(group["workoutSteps"][0]["description"], "uphill sprint")
                coros = coros_payload(original.title, normalized.description, draft)
                self.assertEqual(coros["sections"][2]["repeats"], 5)
                self.assertEqual(coros["sections"][2]["sets"][1]["targetType"], 4)
                self.assertIn("uphill sprint", coros["courseDescription"])

    def test_uphill_sprints_opt_out_and_unknown_recovery_stay_blocked(self):
        for normalize in (normalize_workout, normalize_finalsurge):
            event = self.event("Run: 8 miles + 5x12s uphill sprints")
            self.assertTrue(
                parse(normalize(event, recovery_choice="review").prescription).unresolved
            )
            for tail in (" with 30 sec recovery", " jog downhill", " at maximum heart rate"):
                event = self.event("Run: 8 miles + 5x12s uphill sprints" + tail)
                self.assertTrue(parse(normalize(event).prescription).unresolved)

    def test_flat_repetitions_keep_the_terrain_and_lap_recovery(self):
        original = self.event("Run: 6 miles + 3x25s uphill + 5x20s flat")
        event = normalize_finalsurge(original)
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        hill, flat = draft.steps[-2:]
        self.assertEqual((hill.count, flat.count), (3, 5))
        self.assertEqual(flat.steps[0].duration, 20)
        self.assertEqual(flat.steps[0].label, "on flat terrain")
        self.assertEqual(flat.steps[1].unit, "lap_button")
        self.assertTrue(
            parse(normalize_finalsurge(original, recovery_choice="review").prescription).unresolved
        )
        for account in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(account, event))

    def test_timed_threshold_and_cutdown_reps_preserve_pace_and_set_rest(self):
        original = self.event(
            "Run: Tempo and cutdowns",
            "Warm up 1 mile\n"
            "9 min @ threshold (7:15-25 pace)\n"
            "4 x 1 mile 6:55 down to 6:35 min (2:00-2:15 rest increase rest as you get faster) "
            "3 min after the set\n"
            "7 min @ threshold (7:15-25 pace)\n"
            "Cool down 1 mile",
        )
        event = normalize_finalsurge(original, distance_unit="mi")
        draft = parse(event.prescription)
        self.assertFalse(draft.unresolved)
        warm, opening, transition, reps, set_rest, closing, cool = draft.steps
        self.assertEqual((warm.kind, cool.kind), ("warm_up", "cool_down"))
        self.assertEqual((opening.duration, closing.duration), (540, 420))
        self.assertAlmostEqual(opening.speed_min, 1609.344 / 445)
        self.assertAlmostEqual(closing.speed_max, 1609.344 / 435)
        self.assertEqual(transition.unit, "lap_button")
        self.assertEqual(reps.count, 4)
        work, rest = reps.steps
        self.assertIn("6:55 -> 6:35/mi", work.note)
        self.assertEqual(rest.duration, 135)
        self.assertIn("2:00-2:15 rest", rest.note)
        self.assertIn("increase rest as you get faster", rest.note)
        self.assertTrue(reps.skip_last_recovery)
        self.assertEqual((set_rest.kind, set_rest.duration), ("rest", 180))
        for account in ("123", "coros:us:synthetic"):
            self.assertNotIn("error", review_item(account, event))
        self.assertTrue(
            parse(normalize_finalsurge(original, coaching_policy="strict").prescription).unresolved
        )

    def test_fast_finish_splits_total_without_inventing_pace(self):
        for normalize in (normalize_workout, normalize_finalsurge):
            original = self.event("Run - Long Run: 18 miles w/ last 6 miles fast")
            normalized = normalize(original)
            draft = parse(normalized.prescription)
            self.assertFalse(draft.unresolved)
            self.assertEqual(
                draft.steps,
                (
                    Step("run", 12 * 1609.344, "meters", display_unit="mi"),
                    Step(
                        "run", 6 * 1609.344, "meters", note="last 6 miles fast", display_unit="mi"
                    ),
                ),
            )
            self.assertIn(original.title, normalized.description)
            garmin = garmin_payload(original.title, normalized.description, draft)
            for step in garmin["workoutSegments"][0]["workoutSteps"]:
                self.assertEqual(step["targetType"]["workoutTargetTypeKey"], "no.target")
            coros = coros_payload(original.title, normalized.description, draft)
            self.assertEqual(len(coros["sections"]), 2)
            self.assertIn("last 6 miles fast", coros["courseDescription"])

    def test_unsupported_fast_finish_and_sprint_bounds_stay_for_review(self):
        for text in (
            "18 miles w/ last 0 miles fast",
            "18 miles w/ last 18 miles fast",
            "18 miles w/ last 20 miles fast",
            "18 miles w/ last 6 miles fast at 6:00/mi",
            "18 miles w/ last 6 miles fast or easy",
            "8 miles + 0x12s uphill sprints",
            "8 miles + 101x12s uphill sprints",
            "8 miles + 5x0s uphill sprints",
            "8 miles + 5x3601s uphill sprints",
        ):
            with self.subTest(text=text):
                self.assertTrue(
                    parse(normalize_workout(self.event("Run: " + text)).prescription).unresolved
                )

    def test_substantive_description_wins_over_title(self):
        for normalize in (normalize_workout, normalize_finalsurge):
            event = self.event(
                "Run - Long Run: 18 miles w/ last 6 miles fast", "Coach will clarify"
            )
            self.assertTrue(parse(normalize(event).prescription).unresolved)
            event = self.event(
                "Run: 8 miles + 5x12s uphill sprints", "8 miles + 3x10s uphill sprints"
            )
            draft = parse(normalize(event).prescription)
            self.assertFalse(draft.unresolved)
            self.assertEqual(draft.steps[-1].count, 3)
            self.assertEqual(draft.steps[-1].steps[0].duration, 10)

    def test_finalsurge_long_run_metadata_does_not_hide_title(self):
        event = self.event(
            "Run - Long Run: 18 miles w/ last 6 miles fast",
            "Workout: Run - Long Run\nPlanned: 18 mi",
        )
        draft = parse(normalize_workout(event).prescription)
        self.assertFalse(draft.unresolved)
        self.assertEqual(len(draft.steps), 2)

    def test_incomplete_warmup_description_does_not_hide_fast_finish(self):
        event = self.event("Run - Long Run: 18 miles w/ last 6 miles fast", "Warm up 1 miles")
        self.assertTrue(parse(normalize_finalsurge(event).prescription).unresolved)
