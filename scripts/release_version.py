#!/usr/bin/env python3
"""Tag the checked-out main package version and request its release."""

import os
from pathlib import Path
import subprocess
import sys

from scripts.update_upstreams import api_items, package_version, run


def publish():
    repository = os.environ["GITHUB_REPOSITORY"]
    tag = "v" + package_version(Path("flake.nix").read_text())
    tags = run("git", "tag", "--list").splitlines()
    if tag in tags:
        target = run("git", "rev-parse", f"refs/tags/{tag}^{{commit}}")
        subprocess.run(["git", "merge-base", "--is-ancestor", target, "HEAD"], check=True)
        tagged_version = package_version(run("git", "show", f"{target}:flake.nix"))
        if "v" + tagged_version != tag:
            raise ValueError(f"Tag {tag} points to packageVersion {tagged_version}")
    else:
        target = run("git", "rev-parse", "HEAD")

    published = {
        release["tag_name"]
        for release in api_items(f"repos/{repository}/releases?per_page=100")
        if not release["draft"]
    }
    if tag in published:
        if tag not in tags:
            raise ValueError(f"Published release {tag} is missing its Git tag")
        print(f"Release {tag} already exists; nothing to publish")
        return

    if tag not in tags:
        subprocess.run(["git", "tag", tag, target], check=True)
        subprocess.run(["git", "push", "origin", f"refs/tags/{tag}"], check=True)
        print(f"Pushed {tag} at {target}", flush=True)

    # GITHUB_TOKEN tag pushes do not trigger the Release push event.
    subprocess.run(
        ["gh", "workflow", "run", "release.yml", "--repo", repository, "--ref", tag],
        check=True,
    )
    print(f"Requested Release at {tag}", flush=True)


if __name__ == "__main__":
    try:
        publish()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print(f"Package release request failed: {error}", file=sys.stderr)
        sys.exit(1)
