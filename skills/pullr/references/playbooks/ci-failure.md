# CI failure

**Question:** did this change break the check, or was it already broken?

## Do

1. Run `pullr.py status <repo>` for the failing checks on the latest commit.
   Ignore results from older commits.
2. Read the first real error in the log, not the last line.
3. Check whether the same job fails on the base branch or other recent PRs.
4. Run the job's own command locally, with its versions.
5. Fix what your change broke. Commit, prove, and rerun `submit`, which updates
   the same PR.

## Evidence

The error, the same job's result on the base, and the local run before and
after the fix.

## Stop or change course

- It fails on the base too: leave it out of your PR. Tell the maintainer once,
  with the link, if it blocks them.
- It looks flaky: show a pass and a fail on the same commit. Rerun the job once
  if you're allowed to.
- It needs approval, a secret, or a CLA: that's for a person. Tell the user.
- Never skip a test, loosen a check, or raise a timeout just to get green.

## Hand off

What failed, whose failure it was, what you changed, and the state of each check
now.
