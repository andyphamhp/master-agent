import json
import os
import subprocess
import sys
import time
import unittest

from helpers import A, B, C, SKILL, W1, W2, ProjectCase, lines

USER = "local_99999999-0000-0000-0000-000000000000"  # a session no focus knows
FAST = {"BRIDGE_DEBOUNCE": "0"}


class InboxCase(ProjectCase):
    def setUp(self):
        super().setUp()
        self.git_init()

    def inbox_tool(self, cmd, *args, **kw):
        return self.tool("bridge-inbox.py", cmd, "--notes", self.notes, *args, **kw)

    def two(self):
        a, b = self.create("web", me=A), self.create("ios", me=B)
        self.age(a, 1, attached_minutes=90)  # A attached first: it holds the duty
        self.age(b, 1, attached_minutes=50)
        self.inbox_tool("register", me=A)
        self.inbox_tool("register", me=B)
        return a, b

    def stop(self, who, cwd=None, cli=None, text="done", extra=None):
        """Run the Stop hook as the app does for the session `who`."""
        data = {"session_id": cli or "cli-" + (who or "none")[6:10], "cwd": cwd or self.repo,
                "last_assistant_message": text}
        return self.tool("bridge-inbox.py", "hook", me=who, cli=data["session_id"], stdin=json.dumps(data),
                         extra_env=extra)

    def bridges(self):
        with open(self.registry) as f:
            return json.load(f)["bridges"]


class RegistryTest(InboxCase):
    def test_second_focus_keeps_first_registered(self):
        a, b = self.two()
        self.assertEqual(sorted(x["focus"] for x in self.bridges()), sorted([a, b]))
        self.assertEqual({x["repo"] for x in self.bridges()}, {self.repo})
        self.inbox_tool("register", me=B)
        self.assertEqual(len(self.bridges()), 2)
        self.inbox_tool("unregister", me=B)
        self.assertEqual([x["focus"] for x in self.bridges()], [a])

    def test_concurrent_registry_writes(self):
        # A large registry keeps each read-modify-write open long enough for writers to collide.
        old = [{"repo": f"/r{i}", "notes": f"/n{i}", "session": "s"} for i in range(20000)]
        with open(self.registry, "w") as f:
            json.dump({"bridges": old}, f)
        mes = [f"local_{i:08d}-0000-0000-0000-000000000000" for i in range(10)]
        for i, me in enumerate(mes):
            self.focus("join", "--new", "--title", f"f{i}", me=me)
        env = {"PATH": os.environ["PATH"], "BRIDGE_REGISTRY": self.registry}
        procs = [subprocess.Popen([sys.executable, "-I", os.path.join(SKILL, "bridge-inbox.py"), "register",
                                   "--notes", self.notes], env={**env, "CLAUDE_CODE_HOST_SESSION_ID": me},
                                  stdout=subprocess.DEVNULL) for me in mes]
        self.assertEqual([p.wait(timeout=60) for p in procs], [0] * 10)
        self.assertEqual(len(self.bridges()), len(old) + 10)

    def test_legacy_entry_is_kept_and_can_be_removed(self):
        with open(self.registry, "w") as f:
            json.dump({"bridges": [{"repo": "/other", "notes": "/other/n", "session": "s"}]}, f)
        a = self.create("web")
        self.inbox_tool("register")
        self.assertEqual(len(self.bridges()), 2)
        self.tool("bridge-inbox.py", "unregister", "--notes", "/other/n", "--legacy", me=None)
        self.assertEqual([x["focus"] for x in self.bridges()], [a])


class HookTest(InboxCase):
    def test_hook_routes_to_owner_only(self):
        a, b = self.two()
        self.focus("own", "--worker", W1, me=B)
        self.stop(W1, text="PR opened")
        self.assertEqual(self.inbox(a), [])
        event, = self.inbox(b)
        self.assertEqual((event["type"], event["host"], event["text"]), ("stop", W1, "PR opened"))

    def test_hook_ignores_master_stops(self):
        a, b = self.two()
        self.stop(A)
        self.stop(B)
        self.stop(B, cli="cli-after-clear")  # the CLI id changed, the app id did not
        self.stop(None, cli="cli-bbbb")  # no app id: known by the CLI id
        self.assertEqual(self.inbox(a) + self.inbox(b), [])

    def test_taken_over_master_stays_ignored(self):
        a, b = self.two()
        self.focus("attach", b, "--force", me=C)
        self.stop(B)
        self.assertEqual(self.inbox(a) + self.inbox(b), [])

    def test_a_stop_that_beat_ownership_reaches_the_owner(self):
        a, b = self.two()
        self.stop(W1, text="first")
        self.stop(W1, text="quick")  # both before ownership: the duty focus got them
        out = self.focus("own", "--worker", W1, me=B)
        self.assertIn("EARLIER_STOP", out)
        self.assertEqual([(e["type"], e["text"]) for e in self.inbox(b)], [("stop", "quick")])
        self.focus("own", "--worker", W1, "--pr", "3", me=B)
        self.assertEqual(len(self.inbox(b)), 1)

    def test_the_duty_focus_is_reminded_without_a_second_inbox_line(self):
        a, b = self.two()
        self.stop(W1, text="quick")  # A saw it as UNOWNED and may have passed it over
        out = self.focus("own", "--worker", W1, me=A)
        self.assertIn("EARLIER_STOP", out)
        self.assertIn("quick", out)
        self.assertEqual([e["type"] for e in self.inbox(a)], ["unowned"])
        self.assertNotIn("EARLIER_STOP", self.focus("own", "--worker", W1, "--pr", "3", me=A))

    def test_unowned_stop_goes_to_duty_only(self):
        a, b = self.two()
        self.stop(USER)
        self.assertEqual([e["type"] for e in self.inbox(a)], ["unowned"])
        self.assertEqual(self.inbox(b), [])

    def test_unowned_follows_the_duty(self):
        a, b = self.two()
        self.inbox_tool("unregister", me=A)  # A stopped watching: B takes the duty
        self.stop(USER)
        self.assertEqual((len(self.inbox(a)), len(self.inbox(b))), (0, 1))

    def test_owner_found_by_worktree_when_id_is_not_recorded(self):
        a, b = self.two()
        tree = self.worktree("feat/x")
        self.focus("own", "--worker", W1, "--worktree", tree, me=B)
        self.stop(W2, cwd=os.path.join(tree))
        self.assertEqual((len(self.inbox(a)), self.inbox(b)[0]["type"]), (0, "stop"))

    def test_worker_in_the_shared_checkout_does_not_capture_strangers(self):
        a, b = self.two()
        self.focus("own", "--worker", W1, "--worktree", self.repo, me=B)
        self.stop(USER)
        self.assertEqual((len(self.inbox(a)), len(self.inbox(b))), (1, 0))

    def test_shared_checkout_of_another_repo_does_not_capture_strangers(self):
        a, b = self.two()
        other = os.path.join(self._tmp.name, "docs")
        self.git_init(other)
        self.focus("own", "--worker", W1, "--worktree", other, me=B)
        self.stop(USER, cwd=other)
        self.assertEqual(self.inbox(a) + self.inbox(b), [])

    def test_owned_worker_in_another_repo_is_still_routed(self):
        a, b = self.two()
        other = os.path.join(self._tmp.name, "docs")
        self.git_init(other)
        self.focus("own", "--worker", W1, me=B)
        self.stop(W1, cwd=other)
        self.stop(USER, cwd=other)
        self.assertEqual((len(self.inbox(a)), len(self.inbox(b))), (0, 1))

    def test_nothing_registered_writes_nothing(self):
        a = self.create("web")
        self.stop(USER)
        self.assertEqual(self.inbox(a), [])

    def test_legacy_bridge_is_still_served(self):
        old = os.path.join(self._tmp.name, "old-notes")
        with open(self.registry, "w") as f:
            json.dump({"bridges": [{"repo": self.repo, "notes": old, "session": "cli-old"}]}, f)
        self.stop(USER, text="hello")
        self.stop(C, cli="cli-old")  # the old bridge itself
        with open(os.path.join(old, "state", "inbox.jsonl")) as f:
            self.assertEqual([json.loads(l)["text"] for l in f], ["hello"])

    def test_hook_never_fails(self):
        a, b = self.two()
        self.write("{broken", "focus", a, "focus.json")
        for stdin in ("not json", "", json.dumps({"cwd": self.repo, "session_id": "x"})):
            self.assertEqual(self.tool("bridge-inbox.py", "hook", stdin=stdin, me=USER), "")
        with open(self.registry, "w") as f:
            f.write("{broken")
        self.assertEqual(self.stop(USER), "")


class WatchTest(InboxCase):
    def watch(self, me=B, **kw):
        return self.inbox_tool("watch", "--once", me=me, extra_env=FAST, **kw)

    def test_prints_every_memory_line_and_one_line_per_session(self):
        a, b = self.two()
        self.focus("own", "--worker", W1, me=B)
        self.stop(W1, text="first")
        self.stop(W1, text="second")
        self.memory("add", "--kind", "fact", "one", me=A)
        self.memory("add", "--kind", "decision", "two", me=A)
        out = self.watch()
        self.assertEqual([l[1:] for l in lines(out, "MEMORY")], [[a, "fact", "one"], [a, "decision", "two"]])
        stopped, = lines(out, "STOPPED")
        self.assertEqual((stopped[2], stopped[4]), (W1, "second"))
        self.assertEqual(self.watch(), "")  # the offset moved

    def test_unowned_events_are_labelled(self):
        a, b = self.two()
        self.stop(USER)
        self.assertEqual(len(lines(self.watch(me=A), "UNOWNED")), 1)

    def test_events_from_before_the_first_watch_are_not_lost(self):
        a, b = self.two()
        self.memory("add", "--kind", "fact", "early", me=A)
        self.assertIn("early", self.watch())

    def test_half_written_line_waits(self):
        a, b = self.two()
        self.write('{"type": "memory", "from": "x", "kind": "fact", "text": "whole"}\n{"type": "mem',
                   "focus", b, "state", "inbox.jsonl")
        self.assertEqual(len(lines(self.watch(), "MEMORY")), 1)
        with open(self.path("focus", b, "state", "inbox.jsonl"), "a") as f:
            f.write('ory", "from": "x", "kind": "fact", "text": "rest"}\n')
        self.assertIn("rest", self.watch())

    def test_watching_stamps_the_session_so_pushes_need_no_message(self):
        a, b = self.two()
        self.age(b, 60)
        self.watch()
        self.assertIn("watch", self.record(b)["session"])
        self.assertEqual(lines(self.memory("add", "--kind", "fact", "x", me=A), "NOTIFY"), [])
        self.inbox_tool("unregister", me=B)
        self.assertEqual(len(lines(self.memory("add", "--kind", "fact", "y", me=A), "NOTIFY")), 1)

    def test_watch_ends_when_taken_over(self):
        a, b = self.two()
        self.focus("attach", b, "--force", me=C)
        self.assertIn("TAKEN_OVER", self.watch(ok=False))

    def test_running_watch_wakes_on_a_new_event(self):
        a, b = self.two()
        env = {"PATH": os.environ["PATH"], "CLAUDE_CODE_HOST_SESSION_ID": B, "BRIDGE_DEBOUNCE": "0",
               "BRIDGE_REGISTRY": self.registry}
        p = subprocess.Popen([sys.executable, os.path.join(SKILL, "bridge-inbox.py"), "watch", "--notes",
                              self.notes], env=env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        time.sleep(0.5)
        started = time.time()
        self.memory("add", "--kind", "fact", "live", me=A)
        self.assertIn("live", p.stdout.readline())
        self.assertLess(time.time() - started, 15)


class QuietTest(InboxCase):
    def test_quiet_counts_per_focus(self):
        a, b = self.two()
        self.assertIn("QUIET 1/2", self.inbox_tool("quiet", "yes", me=A))
        self.assertIn("QUIET 1/2", self.inbox_tool("quiet", "yes", me=B))
        self.assertIn("BUSY", self.inbox_tool("quiet", "no", me=B))
        self.assertIn("STOP_WATCH", self.inbox_tool("quiet", "yes", me=A))


if __name__ == "__main__":
    unittest.main()
