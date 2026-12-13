import contextlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import release_version as publisher


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.remote = root / "remote.git"
        self.git("init", "--bare", "--quiet", str(self.remote))
        work = root / "work"
        work.mkdir()
        old_cwd = Path.cwd()
        os.chdir(work)
        self.addCleanup(os.chdir, old_cwd)
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("config", "user.name", "Release test")
        self.git("config", "user.email", "release-test@example.invalid")
        self.git("remote", "add", "origin", str(self.remote))
        Path("flake.nix").write_text('packageVersion = "1.1.1";\n')
        self.commit()
        self.git("push", "--quiet", "origin", "main")
        self.env = patch.dict(os.environ, {"GITHUB_REPOSITORY": "example/project"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.releases = []
        self.dispatches = []

    def git(self, *args):
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.PIPE).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "--quiet", "-m", "Update source")
        return self.git("rev-parse", "HEAD")

    def remote_tag(self):
        return self.git("--git-dir", str(self.remote), "rev-parse", "refs/tags/v1.1.1")

    def tag(self, target="HEAD"):
        self.git("tag", "v1.1.1", target)
        self.git("push", "--quiet", "origin", "refs/tags/v1.1.1")

    def execute(self, *, dispatch_failure=False, api_failure=False):
        real_run = subprocess.run

        def command(args, **kwargs):
            if args[0] == "gh":
                self.assertEqual(self.remote_tag(), self.git("rev-parse", "refs/tags/v1.1.1"))
                self.dispatches.append(args)
                if dispatch_failure:
                    raise subprocess.CalledProcessError(1, args)
                return subprocess.CompletedProcess(args, 0)
            kwargs.setdefault("stdout", subprocess.PIPE)
            kwargs.setdefault("stderr", subprocess.PIPE)
            return real_run(args, **kwargs)

        def api(endpoint):
            self.assertEqual(endpoint, "repos/example/project/releases?per_page=100")
            if api_failure:
                raise subprocess.CalledProcessError(1, ["gh", "api"])
            return self.releases

        with (
            patch.object(publisher, "api_items", side_effect=api),
            patch.object(publisher.subprocess, "run", side_effect=command),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            publisher.publish()

    def test_new_source_version_pushes_exact_commit_then_dispatches_tag(self):
        head = self.git("rev-parse", "HEAD")
        self.execute()
        self.assertEqual(self.remote_tag(), head)
        self.assertEqual(self.dispatches, [
            ["gh", "workflow", "run", "release.yml", "--repo", "example/project",
             "--ref", "v1.1.1"],
        ])

    def test_unchanged_published_version_does_not_retag_or_dispatch(self):
        self.tag()
        target = self.remote_tag()
        Path("README.md").write_text("Documentation-only follow-up\n")
        self.commit()
        self.releases = [{"tag_name": "v1.1.1", "draft": False}]
        self.execute()
        self.assertEqual(self.remote_tag(), target)
        self.assertEqual(self.dispatches, [])

    def test_unpublished_tag_retries_its_original_commit_after_main_advances(self):
        self.git("tag", "--annotate", "v1.1.1", "--message", "Package release")
        self.git("push", "--quiet", "origin", "refs/tags/v1.1.1")
        target = self.remote_tag()
        Path("README.md").write_text("Documentation-only follow-up\n")
        self.commit()
        self.execute()
        self.assertEqual(self.remote_tag(), target)
        self.assertEqual(self.dispatches[0][-2:], ["--ref", "v1.1.1"])

    def test_dispatch_failure_can_be_retried_without_moving_the_tag(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.execute(dispatch_failure=True)
        target = self.remote_tag()
        self.execute()
        self.assertEqual(self.remote_tag(), target)
        self.assertEqual(len(self.dispatches), 2)

    def test_tag_outside_main_history_fails_without_dispatch(self):
        unrelated = self.git("commit-tree", "HEAD^{tree}", "-m", "Unrelated history")
        self.tag(unrelated)
        with self.assertRaises(subprocess.CalledProcessError):
            self.execute()
        self.assertEqual(self.remote_tag(), unrelated)
        self.assertEqual(self.dispatches, [])

    def test_tag_with_wrong_source_version_is_not_reused(self):
        Path("flake.nix").write_text('packageVersion = "1.1.0";\n')
        target = self.commit()
        self.tag()
        Path("flake.nix").write_text('packageVersion = "1.1.1";\n')
        self.commit()
        with self.assertRaisesRegex(ValueError, "points to packageVersion"):
            self.execute()
        self.assertEqual(self.remote_tag(), target)
        self.assertEqual(self.dispatches, [])

    def test_concurrent_remote_tag_collision_is_not_overwritten(self):
        target = self.git("rev-parse", "HEAD")
        self.git("--git-dir", str(self.remote), "tag", "v1.1.1", target)
        Path("README.md").write_text("Later source\n")
        self.commit()
        with self.assertRaises(subprocess.CalledProcessError):
            self.execute()
        self.assertEqual(self.remote_tag(), target)
        self.assertEqual(self.dispatches, [])

    def test_api_failure_does_not_create_a_tag(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.execute(api_failure=True)
        self.assertEqual(self.git("tag", "--list"), "")
        self.assertEqual(self.dispatches, [])

    def test_published_release_with_missing_tag_fails_without_recreating_it(self):
        self.releases = [{"tag_name": "v1.1.1", "draft": False}]
        with self.assertRaisesRegex(ValueError, "missing its Git tag"):
            self.execute()
        self.assertEqual(self.git("tag", "--list"), "")
        self.assertEqual(self.dispatches, [])


if __name__ == "__main__":
    unittest.main()
