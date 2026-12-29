"""Stands in for gh. State is a JSON file; every write is logged. No network."""
import json
import os
import re
import sys
from pathlib import Path

DB = Path(os.environ["FAKE_GH_DB"])
db = json.loads(DB.read_text("utf-8"))
args = sys.argv[1:]


def finish(data, code=0):
    DB.write_text(json.dumps(db), "utf-8")
    print(json.dumps(data) if not code else data, file=sys.stderr if code else sys.stdout)
    sys.exit(code)


if db.get("offline"):
    finish("error connecting to api.github.com", 1)
assert args[:2] == ["api", "-X"], args
method, path = args[2], args[3]
fields = dict(a.split("=", 1) for f, a in zip(args[4:], args[5:]) if f == "-f")

if method == "POST":
    body = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    db["writes"].append([path, body])
    if db.get("deny_writes"):
        finish("HTTP 403: Resource not accessible", 1)
    if m := re.fullmatch(r"repos/(.+)/pulls", path):
        owner, _, ref = body["head"].rpartition(":")
        n = 100 + len(db["pulls"])
        pr = {"number": n, "html_url": f"https://github.com/{m[1]}/pull/{n}", "state": "open",
              "user": {"login": db["login"]}, "merged_at": None, "merged": False, "body": body["body"],
              "head": {"ref": ref, "sha": db["next_sha"],
                       "repo": {"full_name": f"{owner}/app" if owner else m[1]}}}
        db["pulls"].append(pr)
        if db.get("crash_after_create"):
            db["offline"] = True
            finish("unexpected EOF", 1)
        finish(pr)
    if m := re.fullmatch(r"repos/(.+)/issues/(\d+)/comments", path):
        c = {"user": {"login": db["login"]}, "body": body["body"],
             "html_url": f"https://github.com/{m[1]}/pull/{m[2]}#issuecomment-1"}
        db["comments"].append(c)
        finish(c)
    sys.exit(f"unexpected write {path}")

assert method == "GET", args
if path == "user":
    finish({"login": db["login"]})
if path in db["get"]:
    finish(db["get"][path])
if re.fullmatch(r"repos/[^/]+/[^/]+/pulls", path):
    owner, ref = fields["head"].split(":")
    finish([p for p in db["pulls"] if p["head"]["ref"] == ref
            and p["head"]["repo"]["full_name"].startswith(owner + "/")])
if m := re.fullmatch(r"repos/[^/]+/[^/]+/pulls/(\d+)", path):
    finish(next(p for p in db["pulls"] if p["number"] == int(m[1])))
if path.endswith("/comments"):
    finish(db["comments"])
if path.endswith(("/reviews", "/timeline")):
    finish([])
if path.endswith("/check-runs"):
    finish({"total_count": len(db["checks"]), "check_runs": db["checks"]})
if path.endswith("/status"):
    finish({"statuses": []})
finish(f"HTTP 404: {path}", 1)
