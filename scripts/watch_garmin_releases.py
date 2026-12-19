"""Open one maintenance issue for each observed newer stable Garmin SDK release."""

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

UPSTREAM = "cyberjunky/python-garminconnect"


def gh(*args):
    result = subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def version(tag):
    if not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        raise ValueError(f"Unexpected release version: {tag}")
    return tuple(map(int, tag.lstrip("v").split(".")))


def pinned_version():
    with (Path(__file__).resolve().parents[1] / "pyproject.toml").open("rb") as handle:
        requirements = tomllib.load(handle)["project"]["optional-dependencies"]["garmin"]
    for requirement in requirements:
        match = re.match(r"garminconnect==(\d+\.\d+\.\d+)(?:\s*;|$)", requirement)
        if match:
            return match.group(1)
    raise ValueError("Could not locate the pinned Garmin SDK version")


def check_release(repository, pinned):
    release = gh(f"repos/{UPSTREAM}/releases/latest")
    tag = release["tag_name"]
    if version(tag) <= version(pinned):
        print(f"Garmin SDK {pinned} is current.")
        return

    title = f"Update garminconnect to {tag.lstrip('v')}"
    endpoint = f"repos/{repository}/issues"
    pages = gh("--paginate", "--slurp", f"{endpoint}?state=all&per_page=100")
    if any(
        issue["title"] == title and "pull_request" not in issue for page in pages for issue in page
    ):
        print(f"Issue already exists: {title}")
        return

    body = (
        f"WorkoutBridge currently pins `garminconnect=={pinned}`. "
        f"Upstream published [{tag}]({release['html_url']}).\n\n"
        "- Review the release notes for authentication, token refresh, and publishing changes.\n"
        "- Update the dependency and lockfile, then run the full test suite.\n"
        "- Update the hosted service's pinned WorkoutBridge revision where applicable."
    )
    gh("--method", "POST", endpoint, "-f", f"title={title}", "-f", f"body={body}")
    print(f"Opened issue: {title}")


if __name__ == "__main__":
    check_release(os.environ["GITHUB_REPOSITORY"], pinned_version())
