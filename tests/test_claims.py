import json
import os
import subprocess
import sys
import unittest

from helpers import A, B, SKILL, W1, ProjectCase, lines


class ClaimCase(ProjectCase):
    def two(self):
        return self.create("web", me=A), self.create("ios", me=B)

    def claim(self, name, *paths, me=A, **kw):
        args = ["--name", name]
        for p in paths:
            args += ["--path", p]
        return self.focus("claim", *args, me=me, **kw)


class OverlapTest(ClaimCase):
    def test_records_a_claim_without_warning_when_disjoint(self):
        a, b = self.two()
        self.claim("landing", "apps/web", me=A)
        out = self.claim("ios-fix", "ios/", me=B)
        self.assertIn("CLAIMED", out)
        self.assertEqual(lines(out, "OVERLAP") + lines(out, "USE_WORKTREE"), [])
        self.assertEqual(self.record(b)["claims"], [{"name": "ios-fix", "worker": "", "paths": ["ios"]}])

    def test_claim_overlap_warns(self):
        a, b = self.two()
        self.claim("landing", "apps/web", me=A)
        out = self.claim("header", "apps/web/header.tsx", me=B)
        self.assertEqual(lines(out, "OVERLAP"),
                         [["OVERLAP", a, "landing", "apps/web", "apps/web/header.tsx"]])
        self.assertEqual(len(lines(out, "USE_WORKTREE")), 1)
        self.assertEqual(len(self.record(b)["claims"]), 1)  # warns, never blocks

    def test_parent_folder_overlaps_too(self):
        self.two()
        self.claim("one", "apps/web/header.tsx", me=A)
        self.assertEqual(len(lines(self.claim("two", "apps", me=B), "OVERLAP")), 1)

    def test_sibling_with_same_prefix_does_not_overlap(self):
        self.two()
        self.claim("one", "web", me=A)
        self.assertEqual(lines(self.claim("two", "website", me=B), "OVERLAP"), [])

    def test_paths_are_normalised(self):
        a, b = self.two()
        self.claim("one", "./apps/web/**", os.path.join(self.repo, "ios"), "packages/*.ts", me=A)
        self.assertEqual(self.record(a)["claims"][0]["paths"], ["apps/web", "ios", "packages"])
        self.assertEqual(len(lines(self.claim("two", "Apps/Web/x", "IOS", me=B), "OVERLAP")), 2)

    def test_whole_repo_overlaps_everything(self):
        self.two()
        self.claim("one", ".", me=A)
        self.assertEqual(len(lines(self.claim("two", "ios", me=B), "OVERLAP")), 1)

    def test_own_other_worker_is_reported_but_not_itself(self):
        a = self.create("web")
        self.claim("one", "ios")
        self.assertEqual(lines(self.claim("one", "ios/app"), "OVERLAP"), [])
        self.assertEqual(lines(self.claim("two", "ios"), "OVERLAP")[0][1:3], [a, "one"])
        self.assertEqual(self.record(a)["claims"][0]["paths"], ["ios", "ios/app"])

    def test_released_focus_claims_still_count(self):
        a, b = self.two()
        self.claim("one", "ios", me=A)
        rec = self.record(a)
        rec["session"] = None
        self.write(json.dumps(rec), "focus", a, "focus.json")
        self.assertEqual(len(lines(self.claim("two", "ios", me=B), "OVERLAP")), 1)

    def test_needs_a_path_and_an_attached_session(self):
        self.assertIn("NOT_ATTACHED", self.claim("x", "ios", ok=False))
        self.create("web")
        self.focus("claim", "--name", "x", ok=False)
        self.claim("x", "  ", ok=False)

    def test_parallel_claims_are_all_kept_and_overlap_is_seen(self):
        a, b = self.two()
        env = {"PATH": os.environ["PATH"]}
        procs = [subprocess.Popen(
            [sys.executable, "-I", os.path.join(SKILL, "focus.py"), "claim", "--notes", self.notes,
             "--name", f"n{i}", "--path", "shared"],
            env={**env, "CLAUDE_CODE_HOST_SESSION_ID": me}, stdout=subprocess.PIPE, text=True)
            for i, me in enumerate([A, B])]
        outputs = [p.communicate(timeout=60)[0] for p in procs]
        self.assertEqual(sum(len(lines(o, "OVERLAP")) for o in outputs), 1)
        self.assertEqual(len(self.record(a)["claims"]) + len(self.record(b)["claims"]), 2)


class LifecycleTest(ClaimCase):
    def test_own_binds_the_named_claim_and_remove_clears_it(self):
        a = self.create("web")
        self.claim("landing", "apps/web")
        self.focus("own", "--worker", W1, "--name", "landing")
        self.assertEqual(self.record(a)["claims"][0]["worker"], W1)
        self.focus("own", "--worker", W1, "--remove")
        self.assertEqual(self.record(a)["claims"], [])

    def test_claim_after_own_is_bound_at_once(self):
        a = self.create("web")
        self.focus("own", "--worker", W1, "--name", "landing")
        self.claim("landing", "apps/web")
        self.assertEqual(self.record(a)["claims"][0]["worker"], W1)

    def test_release_by_name_or_worker(self):
        a = self.create("web")
        self.claim("one", "a")
        self.claim("two", "b")
        self.focus("own", "--worker", W1, "--name", "two")
        self.focus("release", "--name", "one")
        self.focus("release", "--worker", W1)
        self.assertEqual(self.record(a)["claims"], [])
        self.assertEqual(len(self.record(a)["workers"]), 1)

    def test_release_unknown_claim_is_an_error(self):
        self.create("web")
        self.focus("release", "--name", "nothing", ok=False)

    def test_move_takes_the_bound_claim(self):
        a, b = self.two()
        self.claim("landing", "apps/web")
        self.focus("own", "--worker", W1, "--name", "landing")
        self.focus("move", "--worker", W1, "--to", b)
        self.assertEqual(self.record(a)["claims"], [])
        self.assertEqual(self.record(b)["claims"][0]["name"], "landing")


if __name__ == "__main__":
    unittest.main()
