"""Run: python3 -m unittest discover tests

Drives the real script against real git repos and a fake gh. GitHub is never
contacted: gh is replaced on PATH, and github.com URLs rewrite to a temp folder.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "pullr"
REPO = "acme/app"
BODY = "Retries lost the chosen folder.\n\n## Verification\n\nFails before, passes after.\n"
REPLY = "> [!NOTE]\n> 🤖 **Model X responding on behalf of dev**\n\nThe retry keeps the folder. The new test covers it.\n"
BUGGY = "def retry(job):\n    return {'folder': None}\n"
FIXED = "def retry(job):\n    return {'folder': job['folder']}\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # A clean install: only the skill folder travels.
        self.skill = self.tmp / "installed" / "pullr"
        shutil.copytree(SKILL, self.skill, ignore=shutil.ignore_patterns("__pycache__"))
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        fake = Path(__file__).with_name("fake_gh.py")
        if os.name == "nt":
            (bin_dir / "gh.cmd").write_text(f'@"{sys.executable}" "{fake}" %*\n')
        else:
            (bin_dir / "gh").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
            (bin_dir / "gh").chmod(0o755)
        remotes = (self.tmp / "remotes").as_posix()
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text(
            f'[url "{remotes}/"]\n\tinsteadOf = https://github.com/\n'
            "[user]\n\tname = dev\n\temail = dev@users.noreply.github.com\n"
            "[core]\n\tautocrlf = false\n[init]\n\tdefaultBranch = main\n")
        self.env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                    "PULLR_STATE": str(self.tmp / "state"), "FAKE_GH_DB": str(self.tmp / "gh.json"),
                    "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
                    "CODEX_HOME": str(self.tmp / "codex"), "PYTHONDONTWRITEBYTECODE": "1"}
        self.env.pop("PULLR_CLAUDE_USAGE", None)

        seed = self.tmp / "seed"
        seed.mkdir()
        self.git("init", "-q", cwd=seed)
        (seed / "app.py").write_text(BUGGY)
        (seed / "other.py").write_text("x = 1\n")
        self.git("add", ".", cwd=seed)
        self.git("commit", "-qm", "seed", cwd=seed)
        for owner in ("acme", "dev"):
            self.git("clone", "-q", "--bare", str(seed), f"{remotes}/{owner}/app.git")
        self.work = self.tmp / "work"
        self.git("clone", "-q", "https://github.com/dev/app.git", str(self.work))
        self.git("remote", "add", "upstream", "https://github.com/acme/app.git", cwd=self.work)

        issue = f"repos/{REPO}/issues/7"
        self.db = {
            "login": "dev", "pulls": [], "comments": [], "writes": [], "checks": [], "next_sha": "",
            "get": {
                f"repos/{REPO}": {"full_name": REPO, "archived": False, "visibility": "public",
                                  "private": False, "default_branch": "main",
                                  "permissions": {"push": False}},
                "repos/dev/app": {"parent": {"full_name": REPO}, "owner": {"login": "dev"},
                                  "private": False},
                issue: {"html_url": "https://github.com/acme/app/issues/7", "state": "open",
                        "title": "Retry loses folder", "assignees": []},
                f"{issue}/timeline": []}}
        self.put()

    def put(self):
        Path(self.env["FAKE_GH_DB"]).write_text(json.dumps(self.db), "utf-8")

    def get(self):
        self.db = json.loads(Path(self.env["FAKE_GH_DB"]).read_text("utf-8"))
        return self.db

    def git(self, *args, cwd=None):
        p = subprocess.run(["git", *args], cwd=cwd, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def pullr(self, *args, code=0):
        p = subprocess.run([sys.executable, str(self.skill / "scripts" / "pullr.py"), *map(str, args)],
                           env=self.env, cwd=self.work, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return json.loads(p.stdout)

    def fix(self):
        """Fail first on the base, then pass on a committed branch."""
        check = [sys.executable, "-c", "import app; assert app.retry({'folder': 'a'})['folder'] == 'a'"]
        run = lambda: subprocess.run(check, cwd=self.work, env=self.env, capture_output=True).returncode
        self.assertEqual(run(), 1)
        self.git("switch", "-qc", "fix/retry", cwd=self.work)
        (self.work / "app.py").write_text(FIXED)
        self.git("commit", "-qam", "Keep folder on retry", cwd=self.work)
        self.assertEqual(run(), 0)
        self.db["next_sha"] = self.git("rev-parse", "HEAD", cwd=self.work)
        self.put()

    def proven(self, *begin, policy="unstated"):
        self.pullr("begin", REPO, *begin)
        if policy:
            self.pullr("policy", REPO, "--ai", policy, "--source", "CONTRIBUTING.md")
        self.fix()
        self.pullr("note", REPO, "7", "--issue", 7, "--status", "proven", "--checkout", ".")

    def submit(self, code=0, body=BODY):
        (self.tmp / "body.md").write_text(body, "utf-8")
        return self.pullr("submit", REPO, "7", "--title", "Keep folder on retry",
                          "--body-file", self.tmp / "body.md", code=code)

    def comment(self, text=REPLY, number=100, code=0):
        (self.tmp / "reply.md").write_text(text, "utf-8")
        return self.pullr("comment", REPO, number, "--body-file", self.tmp / "reply.md", code=code)


class Modes(Case):
    def test_targets_and_levels(self):
        for words, action, level in [
                ([REPO], "contribute", "submit"), ([], "contribute", "submit"),
                ([REPO, "--discover"], "discover", "none"), (["--discover"], "discover", "none"),
                ([REPO, "--local", "--limit", "2"], "contribute", "local"),
                ([REPO, "--review"], "review", "none"), ([REPO, "--status"], "status", "none"),
                ([REPO, "--discover", "--local"], "discover", "none")]:
            with self.subTest(words=words):
                r = self.pullr("begin", *words)
                self.assertEqual((r["repo"], r["action"], r["level"]), (REPO, action, level))
        for url, kind, n in [("https://github.com/acme/app/issues/7", "issue", 7),
                             ("https://github.com/acme/app/pull/9/files", "pr", 9),
                             ("https://github.com/acme/app.git", "repo", None)]:
            r = self.pullr("begin", url, "--local")
            self.assertEqual((r["repo"], r["kind"], r["number"]), (REPO, kind, n))

    def test_bad_requests(self):
        for words in (["--discover", "--review"], ["--status", "--limit", "2"], ["--limit", "0"],
                      ["--resume", "--status"], ["--merge"], ["--limit", "x"], ["https://evil.test/a/b"]):
            with self.subTest(words=words):
                self.assertIn("error", self.pullr("begin", *words, code=2))
        self.assertIn("nothing saved", self.pullr("begin", REPO, "--resume", code=2)["error"])

    def test_resume_never_widens(self):
        self.pullr("begin", REPO, "--discover", "--limit", 1)
        r = self.pullr("begin", REPO, "--resume", "--limit", 9)
        self.assertEqual((r["level"], r["limit"]), ("none", 1))
        self.pullr("begin", REPO)
        self.assertEqual(self.pullr("begin", REPO, "--resume", "--local")["level"], "local")
        self.assertEqual(self.pullr("begin", REPO, "--resume")["level"], "local")

    def test_read_only_and_local_modes_cannot_write(self):
        self.fix()
        for flag in ("--discover", "--local"):
            self.pullr("begin", REPO, flag)
            self.pullr("policy", REPO, "--ai", "allowed", "--source", "x")
            self.pullr("note", REPO, "7", "--status", "proven", "--checkout", ".")
            self.assertIn("never writes", self.submit(1)["blocked"])
            self.assertIn("never writes", self.comment(code=1)["blocked"])
        self.assertEqual(self.get()["writes"], [])
        self.assertEqual(self.git("branch", "--list", "fix/*", cwd=self.tmp / "remotes/dev/app.git"), "")

    def test_status_and_review_change_nothing(self):
        self.pullr("begin", REPO)
        saved = next((self.tmp / "state").glob("*.json"))
        before = saved.read_bytes()
        self.pullr("begin", REPO, "--status")
        self.pullr("begin", REPO, "--review")
        self.pullr("status", REPO)
        self.assertEqual(saved.read_bytes(), before)
        self.assertEqual(self.get()["writes"], [])


class Discovery(Case):
    def test_duplicate_issue(self):
        self.assertTrue(self.pullr("overlap", REPO, 7)["clear"])
        self.db["get"][f"repos/{REPO}/issues/7/timeline"] = [{"event": "cross-referenced", "source": {
            "issue": {"html_url": "https://github.com/acme/app/pull/8", "title": "Fix", "state": "open",
                      "user": {"login": "someone"}, "pull_request": {"merged_at": None}}}}]
        self.put()
        r = self.pullr("overlap", REPO, 7)
        self.assertFalse(r["clear"])
        self.assertIn("already underway", r["reasons"][0])
        # And it is checked again right before submitting.
        self.proven()
        self.assertIn("already underway", self.submit(1)["blocked"])
        self.assertEqual(self.get()["writes"], [])

    def test_ranking_and_memory(self):
        self.pullr("begin", REPO, "--discover")
        flat = lambda n: json.dumps({k: n for k in ("demand", "impact", "provable", "small", "clear")})
        self.pullr("note", REPO, "a", "--score", flat(2), "--confidence", "high")
        self.pullr("note", REPO, "b", "--score", flat(5), "--confidence", "low")
        self.pullr("note", REPO, "c", "--status", "rejected", "--reason", "fix underway")
        self.pullr("note", REPO, "d", "--status", "rejected", code=2)
        self.pullr("note", REPO, "a", "--score", '{"demand": 9}', code=2)
        r = self.pullr("rank", REPO)
        self.assertEqual(sum(r["weights"].values()), 100)
        self.assertEqual([(c["key"], c["score"]) for c in r["ranked"]], [("b", 100), ("a", 40)])
        self.assertEqual(self.pullr("begin", REPO)["candidates"]["c"]["reason"], "fix underway")


class Submitting(Case):
    def test_opens_one_pr_from_the_fork(self):
        self.proven()
        self.assertFalse(self.submit()["already_existed"])
        self.assertTrue(self.submit()["already_existed"])
        writes = self.get()["writes"]
        self.assertEqual(len(writes), 1)
        self.assertEqual((writes[0][1]["head"], writes[0][1]["base"]), ("dev:fix/retry", "main"))
        self.assertEqual(self.git("rev-parse", "fix/retry", cwd=self.tmp / "remotes/dev/app.git"),
                         self.db["next_sha"])

    def test_restart_after_pr_created_but_url_not_saved(self):
        self.proven()
        self.db["crash_after_create"] = True
        self.put()
        self.assertIn("failed", self.submit(1)["blocked"])
        saved = json.loads(next((self.tmp / "state").glob("*.json")).read_text("utf-8"))
        self.assertNotIn("pr", saved["candidates"]["7"])
        self.get().update(offline=False, crash_after_create=False)
        self.put()
        row = self.pullr("status", REPO)["repos"][0]["candidates"][0]
        self.assertTrue(row["unrecorded_pr"])
        self.pullr("begin", REPO, "--resume")
        self.pullr("policy", REPO, "--ai", "unstated", "--source", "CONTRIBUTING.md")
        r = self.submit()
        self.assertTrue(r["already_existed"])
        self.assertEqual((r["pr"], r["opened_this_run"]), ("https://github.com/acme/app/pull/100", 1))
        self.assertEqual(len(self.get()["writes"]), 1)

    def test_policy(self):
        self.proven(policy=None)
        self.assertIn("policy not checked", self.submit(1)["blocked"])
        self.pullr("policy", REPO, "--ai", "disallowed", "--source", "CONTRIBUTING.md")
        self.assertIn("does not take AI", self.submit(1)["blocked"])
        self.assertEqual(self.get()["writes"], [])

    def test_blocked_write_keeps_the_work(self):
        self.proven()
        self.db["deny_writes"] = True
        self.put()
        self.assertIn("403", self.submit(1)["blocked"])
        self.db = self.get()
        self.assertEqual(self.db["pulls"], [])
        self.assertEqual(self.pullr("rank", REPO)["unscored"], ["7"])
        self.db["deny_writes"] = False
        self.put()
        self.assertFalse(self.submit()["already_existed"])

    def test_proof_must_be_current(self):
        self.proven()
        (self.work / "app.py").write_text(FIXED + "# later\n")
        self.pullr("note", REPO, "7", "--status", "proven", "--checkout", ".", code=1)
        self.git("commit", "-qam", "later", cwd=self.work)
        self.assertIn("moved after it was proven", self.submit(1)["blocked"])
        self.assertEqual(self.get()["writes"], [])

    def test_upstream_moved(self):
        self.proven()
        for name, blocked in (("other.py", False), ("app.py", True)):
            up = self.tmp / f"up-{name}"
            self.git("clone", "-q", "https://github.com/acme/app.git", str(up))
            (up / name).write_text("y = 2\n")
            self.git("commit", "-qam", name, cwd=up)
            if blocked:
                self.git("push", "-q", cwd=up)
                self.assertIn("changed app.py", self.submit(1)["blocked"])
        self.assertEqual(self.get()["writes"], [])

    def test_wrong_account_limit_and_own_branch(self):
        self.proven("--limit", "1")
        self.submit()
        self.db = self.get()
        self.git("switch", "-qc", "fix/two", cwd=self.work)
        (self.work / "other.py").write_text("x = 3\n")
        self.git("commit", "-qam", "two", cwd=self.work)
        self.pullr("note", REPO, "two", "--status", "proven", "--checkout", ".")
        r = self.pullr("submit", REPO, "two", "--title", "t", "--body-file", self.tmp / "body.md", code=1)
        self.assertIn("limit of 1", r["blocked"])
        self.db["login"] = "other"
        self.put()
        self.assertIn("gh is now other", self.submit(1)["blocked"])
        self.db["login"] = "dev"
        self.put()
        self.git("switch", "-q", "main", cwd=self.work)
        self.pullr("note", REPO, "7", "--status", "proven", "--checkout", ".")
        self.assertIn("topic branch", self.submit(1)["blocked"])

    def test_someone_elses_remote_and_closed_pr(self):
        self.proven()
        self.db["get"]["repos/dev/app"]["parent"] = None
        self.put()
        self.assertIn("is not dev's fork", self.submit(1)["blocked"])
        self.db["get"]["repos/dev/app"]["parent"] = {"full_name": REPO}
        self.put()
        self.submit()
        self.get()["pulls"][0]["state"] = "closed"
        self.put()
        self.assertIn("closed without merging", self.submit(1)["blocked"])

    def test_private_data(self):
        self.proven()
        wrapped = "\nThis paragraph is wrapped at a fixed width, so GitHub\nbreaks it here.\n"
        self.assertIn("hard-wrapped", self.submit(1, BODY + wrapped)["blocked"])
        for leak in ("see /Users/sam/app", "mail sam@corp.com", "ghp_" + "a" * 36):
            self.assertIn("contains", self.submit(1, BODY + leak)["blocked"])
        (self.work / "app.py").write_text(FIXED + "# C:\\Users\\sam\\app\n")
        self.git("commit", "-qam", "oops", cwd=self.work)
        self.pullr("note", REPO, "7", "--status", "proven", "--checkout", ".")
        self.assertIn("diff adds", self.submit(1)["blocked"])
        self.assertEqual(self.get()["writes"], [])


class FollowThrough(Case):
    def setUp(self):
        super().setUp()
        self.proven()
        self.submit()
        self.db = self.get()

    def facts(self):
        return self.pullr("status", REPO)["repos"][0]["candidates"][0]["pr"]

    def test_ci_failure_then_fix_updates_the_same_pr(self):
        self.assertEqual(self.facts()["ci"], "none reported")
        self.db["checks"] = [{"name": "lint", "status": "completed", "conclusion": "failure"},
                             {"name": "unit", "status": "completed", "conclusion": "success"}]
        self.put()
        f = self.facts()
        self.assertEqual((f["ci"], f["failing_checks"], f["submitted"], f["merged"]),
                         ("failing", ["lint"], True, False))
        (self.work / "app.py").write_text(FIXED + "\n")
        self.git("commit", "-qam", "lint", cwd=self.work)
        self.pullr("note", REPO, "7", "--status", "proven", "--checkout", ".")
        self.assertTrue(self.submit()["already_existed"])
        self.assertEqual(self.git("rev-parse", "fix/retry", cwd=self.tmp / "remotes/dev/app.git"),
                         self.git("rev-parse", "HEAD", cwd=self.work))
        self.assertEqual(len(self.get()["writes"]), 1)

    def test_states_stay_distinct(self):
        self.db["checks"] = [{"name": "unit", "status": "completed", "conclusion": "success"}]
        self.put()
        f = self.facts()
        self.assertEqual((f["ci"], f["approved"], f["merged"]), ("passing", False, False))
        reviews = f"repos/{REPO}/pulls/100/reviews"
        self.db["get"][reviews] = [{"state": "APPROVED", "user": {"login": "m"}}]
        self.put()
        self.assertEqual((self.facts()["approved"], self.facts()["merged"]), (True, False))
        self.db["get"][reviews].append({"state": "CHANGES_REQUESTED", "user": {"login": "m"}})
        self.put()
        f = self.facts()
        self.assertEqual((f["approved"], f["changes_requested"]), (False, True))

    def test_reviewer_objection_gets_one_reply(self):
        self.assertFalse(self.comment()["already_existed"])
        self.assertTrue(self.comment()["already_existed"])
        self.assertEqual(len(self.get()["comments"]), 1)
        self.assertIn("NOTE callout", self.comment("Fixed.", code=1)["blocked"])
        self.assertIn("names sam", self.comment(REPLY.replace("dev**", "sam**"), code=1)["blocked"])
        self.assertIn("PRs pullr opened", self.comment(number=55, code=1)["blocked"])


class Usage(Case):
    def test_reserve(self):
        r = self.pullr("usage", "--host", "codex")
        self.assertEqual(set(r["windows"].values()), {"unavailable"})
        d = self.tmp / "codex" / "sessions"
        d.mkdir(parents=True)
        def codex(used, resets):
            w = {"used_percent": used, "window_minutes": 10080, "resets_at": resets}
            (d / "rollout-x.jsonl").write_text(json.dumps(
                {"payload": {"rate_limits": {"primary": None, "secondary": w}}}) + "\n")
        codex(50, time.time() + 999)
        self.assertEqual(self.pullr("usage", "--host", "codex")["windows"]["codex weekly"]["remaining_percent"], 50)
        codex(90, time.time() + 999)
        self.assertTrue(self.pullr("usage", "--host", "codex", code=3)["stop"])
        self.pullr("usage", "--host", "claude")
        codex(95, time.time() - 1)
        self.assertIn("out of date", self.pullr("usage", "--host", "codex")["windows"]["codex weekly"])
        f = self.tmp / "claude.json"
        f.write_text(json.dumps({"rate_limits": {"five_hour": {
            "used_percentage": 91, "resets_at": time.time() + 999}}}))
        self.env["PULLR_CLAUDE_USAGE"] = str(f)
        self.pullr("usage", "--host", "claude", code=3)


class Install(Case):
    def test_links_resolve_inside_the_installed_folder(self):
        for f in self.skill.rglob("*.md"):
            text = f.read_text("utf-8")
            for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
                target = (f.parent / link).resolve()
                self.assertTrue(target.exists(), f"{f.name} -> {link}")
                self.assertTrue(target.is_relative_to(self.skill.resolve()), f"{f.name} -> {link}")

    def test_readme_links(self):
        for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", (ROOT / "README.md").read_text("utf-8")):
            self.assertTrue((ROOT / link).exists(), link)

    def test_frontmatter(self):
        head = (self.skill / "SKILL.md").read_text("utf-8").split("---\n")[1]
        self.assertRegex(head, r"^name: pullr\ndescription: \S.{20,300}\n$")

    def test_examples_pass_their_own_checks(self):
        for name, kind in (("pr-body.md", "pr"), ("reviewer-reply.md", "comment")):
            r = self.pullr("check-text", self.skill / "examples" / name, "--kind", kind)
            self.assertEqual(r["problems"], [])


if __name__ == "__main__":
    unittest.main()
