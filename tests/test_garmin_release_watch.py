import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

spec = spec_from_file_location(
    "watch_garmin_releases",
    Path(__file__).resolve().parents[1] / "scripts/watch_garmin_releases.py",
)
watch = module_from_spec(spec)
spec.loader.exec_module(watch)


class GarminReleaseWatchTests(unittest.TestCase):
    def test_new_release_creates_issue_with_changelog(self):
        release = {"tag_name": "0.3.22", "html_url": "https://example.com/release"}
        with patch.object(watch, "gh", side_effect=[release, [], {}]) as gh:
            watch.check_release("owner/repo", "0.3.19")
        command = gh.call_args_list[-1].args
        self.assertEqual(command[:2], ("--method", "POST"))
        self.assertIn("title=Update garminconnect to 0.3.22", command)
        self.assertTrue(
            any(
                value.startswith("body=") and "https://example.com/release" in value
                for value in command
            )
        )

    def test_current_and_older_versions_do_not_create_issues(self):
        for tag in ("0.3.22", "0.3.9"):
            with (
                self.subTest(tag=tag),
                patch.object(watch, "gh", return_value={"tag_name": tag}) as gh,
            ):
                watch.check_release("owner/repo", "0.3.22")
                gh.assert_called_once()

    def test_existing_issue_is_respected_even_if_closed(self):
        release = {"tag_name": "0.3.22", "html_url": "https://example.com/release"}
        existing = [[{"title": "Update garminconnect to 0.3.22", "state": "closed"}]]
        with patch.object(watch, "gh", side_effect=[release, existing]) as gh:
            watch.check_release("owner/repo", "0.3.19")
        self.assertEqual(gh.call_count, 2)
