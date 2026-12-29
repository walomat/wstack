#!/usr/bin/env python3
"""Deterministic half of the pullr skill: modes, saved state, ranking, usage
reserves, and the checks in front of every GitHub write.

Needs Python 3.9+, git, and an authenticated gh. Every command prints JSON.
Exit codes: 0 ok, 1 blocked or failed, 2 bad input, 3 usage reserve reached.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# What a run may do. "none" writes nothing to GitHub or the target repo,
# "local" may commit locally, "submit" may push topic branches and open PRs.
LEVELS = ["none", "local", "submit"]
DEFAULT_LIMIT = 3
RESERVE = 10  # percent of a usage window to leave untouched
STALE_AFTER = 15 * 60  # seconds before a usage reading stops counting

# Each factor is scored 0-5. Demand weighs most: a perfect fix nobody asked
# for still costs a maintainer an afternoon.
WEIGHTS = {"demand": 30, "impact": 25, "provable": 20, "small": 15, "clear": 10}
STATUSES = ["found", "rejected", "working", "proven", "submitted"]
CONFIDENCE = ["low", "medium", "high"]

SECRETS = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|\bsk-[A-Za-z0-9_-]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b|xox[abprs]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)
HOME_PATH = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+\w|/(?:Users|home)/\w|/c/Users/\w")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
CALLOUT = re.compile(r"\A> \[!NOTE\]\n> 🤖 \*\*(.+) responding on behalf of (\S+)\*\*\n\n(?=\S)")


class Blocked(Exception):
    """A rule stopped the action. The message says which and what to do."""


class BadInput(Exception):
    pass


def out(**data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


# --- processes ---------------------------------------------------------------

def run(cmd, cwd=None, stdin=None):
    exe = shutil.which(cmd[0])
    if not exe:
        raise Blocked(f"{cmd[0]} is not installed or not on PATH")
    p = subprocess.run([exe, *cmd[1:]], cwd=cwd, input=stdin, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        detail = (p.stderr or p.stdout).strip()
        raise Blocked(f"{' '.join(cmd[:3])} failed: {detail}")
    return p.stdout.strip()


def git(*args, cwd=None):
    return run(["git", *args], cwd=cwd)


def api(path, **fields):
    """Read-only GitHub call. GET is explicit because -f would imply POST."""
    cmd = ["gh", "api", "-X", "GET", path]
    for k, v in fields.items():
        cmd += ["-f", f"{k}={v}"]
    return json.loads(run(cmd) or "null")


def api_all(path):
    items, page = [], 1
    while True:
        batch = api(path, per_page=100, page=page)
        items += batch
        if len(batch) < 100:
            return items
        page += 1


# The only two functions that write to GitHub through the API.
def create_pr(repo, payload):
    raw = run(["gh", "api", "-X", "POST", f"repos/{repo}/pulls", "--input", "-"],
              stdin=json.dumps(payload))
    return json.loads(raw)


def create_comment(repo, number, body):
    raw = run(["gh", "api", "-X", "POST", f"repos/{repo}/issues/{number}/comments",
               "--input", "-"], stdin=json.dumps({"body": body}))
    return json.loads(raw)


# --- input -------------------------------------------------------------------

SLUG = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+"


def parse_target(text):
    m = re.fullmatch(
        rf"(?:https?://)?github\.com/({SLUG}?)(?:\.git)?(?:/(issues|pull)/(\d+)[^\s]*)?/?", text)
    if m:
        kind = {"issues": "issue", "pull": "pr", None: "repo"}[m[2]]
        return m[1], kind, int(m[3]) if m[3] else None
    if re.fullmatch(SLUG, text):
        return text, "repo", None
    raise BadInput(f"not a GitHub repo, issue, or PR: {text}")


def parse_remote(url):
    m = re.search(rf"github\.com[:/]({SLUG}?)(?:\.git)?/?$", url)
    return m[1] if m else None


def parse_request(words):
    p = argparse.ArgumentParser(prog="pullr", exit_on_error=False, add_help=False)
    p.add_argument("target", nargs="?")
    for flag in ("discover", "local", "review", "resume", "status"):
        p.add_argument(f"--{flag}", action="store_true")
    p.add_argument("--limit", type=int)
    try:
        a, extra = p.parse_known_args(words)
    except argparse.ArgumentError as e:
        raise BadInput(str(e))
    if extra:
        raise BadInput(f"unknown option: {' '.join(extra)}")
    picked = [f for f in ("discover", "review", "status") if getattr(a, f)]
    if len(picked) > 1:
        raise BadInput(f"--{picked[0]} and --{picked[1]} can't be combined")
    if a.resume and (a.review or a.status):
        raise BadInput("--resume continues a run; use --review or --status on its own")
    if a.limit is not None and (a.review or a.status):
        raise BadInput("--limit only applies when finding or fixing issues")
    if a.limit is not None and a.limit < 1:
        raise BadInput("--limit must be 1 or more")
    a.action = picked[0] if picked else "resume" if a.resume else "contribute"
    a.level = "none" if picked else "local" if a.local else "submit"
    return a


# --- state -------------------------------------------------------------------

def state_dir():
    return Path(os.environ.get("PULLR_STATE") or Path.home() / ".local" / "state" / "pullr")


def state_file(repo):
    return state_dir() / (repo.lower().replace("/", "__") + ".json")


def load(repo):
    f = state_file(repo)
    if not f.exists():
        return {"repo": repo, "run": None, "candidates": {}}
    try:
        return json.loads(f.read_text("utf-8"))
    except ValueError:
        raise Blocked(f"saved state is unreadable: {f}. Move it aside to start over.")


def save(state):
    f = state_file(state["repo"])
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=f.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        json.dump(state, h, indent=2, ensure_ascii=False)
    os.replace(tmp, f)


def current_repo():
    for name in ("upstream", "origin"):
        try:
            repo = parse_remote(git("config", "--get", f"remote.{name}.url"))
        except Blocked:
            continue
        if repo:
            return repo
    raise BadInput("no target given and this folder has no GitHub remote")


def score(factors):
    if set(factors) != set(WEIGHTS):
        raise BadInput(f"score needs exactly: {', '.join(WEIGHTS)}")
    for k, v in factors.items():
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 5:
            raise BadInput(f"{k} must be 0-5")
    return round(sum(WEIGHTS[k] * v / 5 for k, v in factors.items()), 1)


# --- live GitHub facts -------------------------------------------------------

def pr_facts(repo, number):
    """Submitted, CI, approval, and merge are separate facts. Never blend them."""
    pr = api(f"repos/{repo}/pulls/{number}")
    sha = pr["head"]["sha"]
    checks = api(f"repos/{repo}/commits/{sha}/check-runs", per_page=100)
    runs = checks["check_runs"]
    legacy = api(f"repos/{repo}/commits/{sha}/status")
    states = [s["state"] for s in legacy.get("statuses", [])]
    bad = ("failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale")
    if any(r["conclusion"] in bad for r in runs) or {"failure", "error"} & set(states):
        ci = "failing"
    elif any(r["status"] != "completed" for r in runs) or "pending" in states \
            or checks.get("total_count", len(runs)) > len(runs):
        ci = "pending"
    elif runs or states:
        ci = "passing"
    else:
        ci = "none reported"
    latest = {}
    for r in api_all(f"repos/{repo}/pulls/{number}/reviews"):
        if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[(r.get("user") or {}).get("login")] = r["state"]
    return {
        "url": pr["html_url"], "number": number, "head": sha,
        "submitted": True, "open": pr["state"] == "open", "draft": pr.get("draft", False),
        "ci": ci,
        "failing_checks": [r["name"] for r in runs if r["conclusion"] in bad],
        "approved": "APPROVED" in latest.values(),
        "changes_requested": "CHANGES_REQUESTED" in latest.values(),
        "merged": bool(pr.get("merged")),
    }


def linked_prs(repo, issue):
    """PRs that GitHub shows on the issue's timeline, newest state."""
    found = {}
    for e in api_all(f"repos/{repo}/issues/{issue}/timeline"):
        src = (e.get("source") or {}).get("issue") or {}
        if e.get("event") != "cross-referenced" or "pull_request" not in src:
            continue
        found[src["html_url"]] = {
            "url": src["html_url"], "title": src["title"], "author": src["user"]["login"],
            "state": "merged" if src["pull_request"].get("merged_at") else src["state"],
        }
    return list(found.values())


def overlap(repo, issue, login=None):
    i = api(f"repos/{repo}/issues/{issue}")
    prs = linked_prs(repo, issue)
    assignees = [a["login"] for a in i.get("assignees", []) if a["login"] != login]
    reasons = []
    if i["state"] != "open":
        reasons.append(f"issue is closed ({i.get('state_reason') or 'no reason given'})")
    if assignees:
        reasons.append(f"assigned to {', '.join(assignees)}")
    for p in prs:
        if p["author"] == login:
            continue
        if p["state"] == "open":
            reasons.append(f"fix already underway: {p['url']}")
        elif p["state"] == "merged":
            reasons.append(f"a linked PR already merged: {p['url']}")
    return {"issue": i["html_url"], "title": i["title"], "clear": not reasons,
            "reasons": reasons, "linked_prs": prs}


# --- text checks -------------------------------------------------------------

def private_data(text, emails=True):
    found = []
    if SECRETS.search(text):
        found.append("something shaped like a credential")
    if HOME_PATH.search(text):
        found.append("a personal home folder path")
    if emails and any("noreply" not in e and not e.startswith("git@")
                      for e in EMAIL.findall(text)):
        found.append("an email address")
    return found


def check_text(text, kind, login=None, callout=True):
    text = text.replace("\r\n", "\n")
    problems = [f"contains {p}" for p in private_data(text)]
    if not text.strip():
        problems.append("is empty")
    if kind == "pr":
        if "responding on behalf of" in text:
            problems.append("has the comment callout; PR bodies don't use it")
        if not re.search(r"^#+ .*(verif|test|proof)", text, re.I | re.M):
            problems.append("has no Verification section")
    elif callout:
        m = CALLOUT.match(text)
        if not m:
            problems.append("must open with the two-line NOTE callout, a blank line, then the answer")
        elif login and m[2] != login:
            problems.append(f"callout names {m[2]}, but the acting account is {login}")
    prose = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    if re.search(r"^[^\n>#|<]{50,}\n[ ]*[a-z]", prose, re.M):
        problems.append("has hard-wrapped lines, which GitHub shows as line breaks")
    if re.search(r"<(model|harness|public GitHub login|login)>", text):
        problems.append("still has a placeholder")
    return problems


# --- commands ----------------------------------------------------------------

def cmd_begin(a):
    req = parse_request(a.words)
    repo, kind, number = parse_target(req.target) if req.target else (current_repo(), "repo", None)
    if req.review and kind == "issue":
        raise BadInput("--review takes a PR, or a repo to review its local branch")
    state = load(repo)
    old = state["run"]
    level, limit = req.level, req.limit
    if req.resume:
        if not old:
            raise BadInput(f"nothing saved for {repo}; run it without --resume first")
        # A resume can narrow what the saved run allowed, never widen it.
        level = min(old["level"], "none" if req.discover else level, key=LEVELS.index)
        limit = min(old["limit"], limit) if limit else old["limit"]
        state["run"] = {**old, "level": level, "limit": limit, "policy": None}
    elif req.action in ("contribute", "discover"):
        state["run"] = {"id": time.strftime("%Y%m%dT%H%M%S"), "level": level,
                        "limit": limit or DEFAULT_LIMIT, "login": None, "policy": None,
                        "opened": [], "target": number if kind == "issue" else None}
    if req.action not in ("status", "review"):
        save(state)
    out(action=req.action, repo=repo, kind=kind, number=number, level=level,
        may={"commit_locally": level != "none", "write_to_github": level == "submit"},
        limit=None if req.action in ("status", "review") else limit or DEFAULT_LIMIT,
        opened_this_run=(state["run"] or {}).get("opened", []),
        candidates=state["candidates"], state_file=str(state_file(repo)))


def cmd_access(a):
    r = api(f"repos/{a.repo}")
    login = api("user")["login"]
    out(login=login, repo=r["full_name"], visibility=r.get("visibility"),
        archived=r["archived"], default_branch=r["default_branch"],
        can_push=bool((r.get("permissions") or {}).get("push")),
        can_fork=r.get("allow_forking", True))


def cmd_overlap(a):
    out(**overlap(a.repo, a.issue, api("user")["login"]))


def cmd_policy(a):
    state = load(a.repo)
    if not state["run"]:
        raise BadInput("run begin first")
    state["run"]["policy"] = {"ai": a.ai, "source": a.source}
    save(state)
    out(repo=a.repo, policy=state["run"]["policy"],
        next="stop: this repo does not take AI contributions" if a.ai == "disallowed" else "ok")


def cmd_note(a):
    state = load(a.repo)
    c = state["candidates"].setdefault(a.key, {"status": "found", "evidence": []})
    if a.status == "rejected" and not (a.reason or c.get("reason")):
        raise BadInput("a rejection needs --reason so later runs can skip it")
    if a.status == "proven" and not a.checkout:
        raise BadInput("--status proven needs --checkout, to pin the commit you tested")
    if a.status == "submitted":
        raise BadInput("submit records this itself")
    for k in ("title", "url", "issue", "status", "reason", "confidence", "branch", "review"):
        if getattr(a, k) is not None:
            c[k] = getattr(a, k)
    if a.score:
        try:
            c["factors"] = json.loads(a.score)
        except ValueError:
            raise BadInput("--score must be JSON")
        c["score"] = score(c["factors"])
    if a.evidence:
        c["evidence"].append(a.evidence)
    if a.status == "proven":
        if git("status", "--porcelain", cwd=a.checkout):
            raise Blocked("the checkout has uncommitted changes; commit, then rerun the proof")
        c["proven_sha"] = git("rev-parse", "HEAD", cwd=a.checkout)
        c["branch"] = git("branch", "--show-current", cwd=a.checkout)
    save(state)
    out(key=a.key, **c)


def cmd_rank(a):
    items = [{"key": k, **c} for k, c in load(a.repo)["candidates"].items()]
    live = sorted((c for c in items if c["status"] != "rejected" and "score" in c),
                  key=lambda c: -c["score"])
    keep = ("key", "title", "url", "score", "confidence", "status", "factors")
    out(weights=WEIGHTS, ranked=[{k: c.get(k) for k in keep} for c in live],
        unscored=[c["key"] for c in items if c["status"] != "rejected" and "score" not in c],
        rejected=[{"key": c["key"], "reason": c.get("reason")}
                  for c in items if c["status"] == "rejected"])


def cmd_check_text(a):
    problems = check_text(Path(a.file).read_text("utf-8"), a.kind, a.login, not a.no_callout)
    out(ok=not problems, problems=problems)
    return 1 if problems else 0


def write_gate(state):
    """Everything that must hold before any GitHub write."""
    r = state["run"]
    if not r:
        raise BadInput("run begin first")
    if r["level"] != "submit":
        raise Blocked(f"this run is '{r['level']}', which never writes to GitHub")
    if not r["policy"]:
        raise Blocked("contribution policy not checked in this run; read it, then run policy")
    if r["policy"]["ai"] == "disallowed":
        raise Blocked(f"the repo does not take AI contributions ({r['policy']['source']})")
    login = api("user")["login"]
    if r["login"] and r["login"] != login:
        raise Blocked(f"this run started as {r['login']}, but gh is now {login}")
    r["login"] = login
    info = api(f"repos/{state['repo']}")
    if info["archived"]:
        raise Blocked("the repo is archived")
    return login, info


def head_repo(repo, info, login, remote, cwd):
    """Where the branch goes: the repo itself, or the acting account's fork."""
    urls = git("config", "--get-regexp", rf"^remote\.{re.escape(remote)}\.(url|pushurl)$", cwd=cwd)
    slugs = {parse_remote(line.split(" ", 1)[1]) for line in urls.splitlines()}
    if len(slugs) != 1 or None in slugs:
        raise Blocked(f"remote {remote} must point at exactly one GitHub repo")
    head = slugs.pop()
    if head.lower() == repo.lower():
        if not (info.get("permissions") or {}).get("push"):
            raise Blocked(f"{login} can't push to {repo}; push to a fork instead")
        return repo
    h = api(f"repos/{head}")
    parent = (h.get("parent") or {}).get("full_name", "")
    if parent.lower() != repo.lower() or h["owner"]["login"] != login:
        raise Blocked(f"{head} is not {login}'s fork of {repo}")
    if info.get("private") and not h.get("private"):
        raise Blocked("refusing to push private code to a public fork")
    return head


def base_source(repo, cwd):
    for line in git("config", "--get-regexp", r"^remote\..*\.url$", cwd=cwd).splitlines():
        key, url = line.split(" ", 1)
        if (parse_remote(url) or "").lower() == repo.lower():
            return key[len("remote."):-len(".url")]
    return f"https://github.com/{repo}.git"


def find_pr(repo, head, branch):
    prs = api(f"repos/{repo}/pulls", state="all", per_page=100,
              head=f"{head.split('/')[0]}:{branch}")
    prs = [p for p in prs if p["head"]["ref"] == branch
           and ((p["head"].get("repo") or {}).get("full_name") or "").lower() == head.lower()]
    return next((p for p in prs if p["state"] == "open"), prs[0] if prs else None)


def cmd_submit(a):
    """Open the PR, or converge on the one that already exists. Safe to rerun."""
    state = load(a.repo)
    c = state["candidates"].get(a.key)
    if not c or not c.get("proven_sha"):
        raise Blocked(f"{a.key} has no recorded proof; run note --status proven first")
    login, info = write_gate(state)
    cwd, branch, sha = a.checkout, c["branch"], c["proven_sha"]
    base = a.base or info["default_branch"]
    head = head_repo(a.repo, info, login, a.remote, cwd)
    if not branch or branch in (base, info["default_branch"]):
        raise Blocked("work must be on its own topic branch")

    # A crash can leave a PR nobody recorded, so look before doing anything.
    pr = find_pr(a.repo, head, branch)
    if pr and pr["state"] != "open":
        c["pr"] = pr["html_url"]
        save(state)
        what = "merged" if pr.get("merged_at") else "closed without merging"
        raise Blocked(f"{pr['html_url']} from this branch was already {what}; not reopening it")
    if pr and pr["user"]["login"] != login:
        raise Blocked(f"{pr['html_url']} uses this branch but belongs to {pr['user']['login']}")
    adopted = bool(pr)
    if pr and pr["html_url"] not in state["run"]["opened"] and not c.get("pr"):
        state["run"]["opened"].append(pr["html_url"])
    if pr:
        c.update(status="submitted", pr=pr["html_url"], number=pr["number"], head_repo=head)
        save(state)

    if git("rev-parse", f"refs/heads/{branch}", cwd=cwd) != sha:
        raise Blocked("the branch moved after it was proven; rerun the proof and record it again")

    if not pr:
        if len(state["run"]["opened"]) >= state["run"]["limit"]:
            raise Blocked(f"reached this run's limit of {state['run']['limit']} PRs")
        if c.get("issue"):
            o = overlap(a.repo, c["issue"], login)
            if not o["clear"]:
                raise Blocked("; ".join(o["reasons"]))
            mine = [p["url"] for p in o["linked_prs"]
                    if p["author"] == login and p["state"] == "open"]
            if mine:
                raise Blocked(f"you already have a PR for this issue: {mine[0]}")
        if not a.title or not a.body_file:
            raise BadInput("a new PR needs --title and --body-file")
        body = Path(a.body_file).read_text("utf-8")
        problems = check_text(body, "pr") + [f"title contains {p}" for p in private_data(a.title)]
        if problems:
            raise Blocked("PR text " + "; ".join(problems))

    # Did upstream change the same files since the proof was run?
    # Fetch from the real upstream: a fork's copy of the base may be stale.
    git("fetch", "--quiet", "--no-tags", base_source(a.repo, cwd), base, cwd=cwd)
    tip = git("rev-parse", "FETCH_HEAD", cwd=cwd)
    fork_point = git("merge-base", tip, sha, cwd=cwd)
    ours = set(git("diff", "--name-only", fork_point, sha, cwd=cwd).splitlines())
    if not ours:
        raise Blocked("the branch has no changes against the base")
    moved = ours & set(git("diff", "--name-only", fork_point, tip, cwd=cwd).splitlines())
    if moved:
        raise Blocked(f"{base} changed {', '.join(sorted(moved))} since the proof; "
                      "update the branch and prove it again")
    added = "\n".join(line[1:] for line in git("diff", fork_point, sha, cwd=cwd).splitlines()
                      if line.startswith("+") and not line.startswith("+++"))
    leaks = private_data(added, emails=False)
    if leaks:
        raise Blocked("the diff adds " + " and ".join(leaks))

    if not pr or pr["head"]["sha"] != sha:
        git("push", a.remote, f"{sha}:refs/heads/{branch}", cwd=cwd)  # never forced
    if not pr:
        head_ref = branch if head == a.repo else f"{head.split('/')[0]}:{branch}"
        payload = {"title": a.title, "body": body, "head": head_ref, "base": base}
        try:
            pr = create_pr(a.repo, payload)
        except Blocked:
            # The request may have landed even though the reply didn't.
            pr = find_pr(a.repo, head, branch)
            if not pr:
                raise
        state["run"]["opened"].append(pr["html_url"])
        c.update(status="submitted", pr=pr["html_url"], number=pr["number"], head_repo=head)
    save(state)
    out(pr=pr["html_url"], head=sha, already_existed=adopted,
        opened_this_run=len(state["run"]["opened"]), limit=state["run"]["limit"])


def cmd_comment(a):
    state = load(a.repo)
    login, _ = write_gate(state)
    ours = {c.get("number") for c in state["candidates"].values()}
    if a.number not in ours and not a.user_asked:
        raise Blocked("only comments on PRs pullr opened, unless the user asked for this one")
    body = Path(a.body_file).read_text("utf-8").replace("\r\n", "\n").strip()
    problems = check_text(body, "comment", login, not a.no_callout)
    if problems:
        raise Blocked("comment " + "; ".join(problems))
    for c in api_all(f"repos/{a.repo}/issues/{a.number}/comments"):
        if c["user"]["login"] == login and c["body"].replace("\r\n", "\n").strip() == body:
            return out(url=c["html_url"], already_existed=True)
    c = create_comment(a.repo, a.number, body)
    if not c.get("html_url"):
        raise Blocked("GitHub returned no comment URL; check the thread before retrying")
    save(state)
    out(url=c["html_url"], already_existed=False)


def cmd_status(a):
    """Reads GitHub and saved state. Writes neither."""
    repos = [a.repo] if a.repo else sorted(
        json.loads(f.read_text("utf-8"))["repo"] for f in state_dir().glob("*.json"))
    login = None
    result = []
    for repo in repos:
        state = load(repo)
        rows = []
        for key, c in state["candidates"].items():
            row = {"key": key, "title": c.get("title"), "saved_status": c["status"]}
            if c["status"] == "rejected":
                row["reason"] = c.get("reason")
            number = c.get("number")
            if not number and c.get("branch"):
                login = login or api("user")["login"]
                for owner in dict.fromkeys([login, repo.split("/")[0]]):
                    hits = api(f"repos/{repo}/pulls", state="all", head=f"{owner}:{c['branch']}")
                    hits = [h for h in hits if h["user"]["login"] == login]
                    if hits:
                        number, row["unrecorded_pr"] = hits[0]["number"], True
                        break
            row["pr"] = pr_facts(repo, number) if number else None
            rows.append(row)
        result.append({"repo": repo, "run": state["run"], "candidates": rows})
    out(repos=result)


def codex_usage(home, now):
    files = sorted((home / "sessions").rglob("rollout-*.jsonl"),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    for f in files[:5]:
        for line in reversed(f.read_text("utf-8", errors="replace").splitlines()):
            if '"rate_limits"' not in line:
                continue
            try:
                limits = json.loads(line)["payload"]["rate_limits"]
                week = next(w for w in (limits["primary"], limits["secondary"])
                            if w and w["window_minutes"] == 10080)
                return week["used_percent"], week["resets_at"], f.stat().st_mtime
            except (ValueError, KeyError, TypeError, StopIteration):
                continue
    return None


def claude_usage(path):
    p = Path(path)
    w = json.loads(p.read_text("utf-8"))["rate_limits"]["five_hour"]
    return w["used_percentage"], w["resets_at"], p.stat().st_mtime


def cmd_usage(a):
    now = time.time()
    claude = os.environ.get("PULLR_CLAUDE_USAGE")
    readers = {
        "claude session": lambda: claude_usage(claude) if claude else None,
        "codex weekly": lambda: codex_usage(
            Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex"), now),
    }
    windows, stop = {}, False
    for name, read in readers.items():
        try:
            got = read()
        except (OSError, ValueError, KeyError, TypeError):
            got = None
        if not got:
            windows[name] = "unavailable"
        elif got[1] <= now or now - got[2] > STALE_AFTER:
            windows[name] = "unavailable (last reading is out of date)"
        else:
            left = round(100 - got[0], 1)
            # Only the host doing the work can force a stop.
            under = left <= RESERVE
            windows[name] = {"remaining_percent": left, "reserve_reached": under}
            stop = stop or (under and name.startswith(a.host))
    out(reserve_percent=RESERVE, windows=windows, stop=stop)
    return 3 if stop else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="pullr.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *args, help):
        s = sub.add_parser(name, help=help)
        s.set_defaults(fn=fn)
        for names, kw in args:
            s.add_argument(*names, **kw)

    def arg(*names, **kw):
        return names, kw

    repo = arg("repo")
    checkout = arg("--checkout", default=".")
    sub.add_parser("begin", help="parse the user's request and load saved state")
    add("access", cmd_access, repo, help="acting account, permission, visibility")
    add("overlap", cmd_overlap, repo, arg("issue", type=int), help="is someone already on this issue")
    add("policy", cmd_policy, repo, arg("--ai", required=True,
        choices=["allowed", "unstated", "disallowed"]), arg("--source", required=True),
        help="record what the repo says about AI contributions")
    add("note", cmd_note, repo, arg("key"), arg("--status", choices=STATUSES), arg("--title"),
        arg("--url"), arg("--issue", type=int), arg("--reason"), arg("--evidence"),
        arg("--confidence", choices=CONFIDENCE), arg("--branch"), arg("--review"),
        arg("--score", help=f"JSON, 0-5 each: {', '.join(WEIGHTS)}"), arg("--checkout"),
        help="save progress on one candidate")
    add("rank", cmd_rank, repo, help="ranked candidates and past rejections")
    add("check-text", cmd_check_text, arg("file"), arg("--kind", choices=["pr", "comment"],
        required=True), arg("--login"), arg("--no-callout", action="store_true"),
        help="layout and private-data check")
    add("submit", cmd_submit, repo, arg("key"), arg("--title"), arg("--body-file"), arg("--base"),
        arg("--remote", default="origin"), checkout,
        help="open the PR, or update the existing one")
    add("comment", cmd_comment, repo, arg("number", type=int), arg("--body-file", required=True),
        arg("--user-asked", action="store_true"), arg("--no-callout", action="store_true"),
        help="post one comment")
    add("status", cmd_status, arg("repo", nargs="?"), help="live PR state, read-only")
    add("usage", cmd_usage, arg("--host", choices=["claude", "codex"], required=True),
        help="usage left against the reserve")
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["begin"]:  # everything after it is the user's own words
        a = argparse.Namespace(fn=cmd_begin, words=[w for w in argv[1:] if w != "--"])
    else:
        a = p.parse_args(argv)
    try:
        return a.fn(a) or 0
    except BadInput as e:
        out(error=str(e))
        return 2
    except (Blocked, OSError) as e:
        out(blocked=str(e))
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
