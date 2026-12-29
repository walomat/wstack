# Review

**Question:** how could this change be wrong?

Used on someone's PR with `--review`, and on your own diff before submitting.

## Do

1. Pick the reviewer. Use the one the user configured, else a fresh subagent.
   One is enough. With neither, review it yourself after rereading the issue
   from scratch, and record that.
2. Give them the issue, the repo's constraints, the full diff, and the proof.
   Leave out your opinion and any hope that it passes. Ask:

   > Find inputs, states, or orderings where this change does the wrong thing.
   > For each, give the steps, the result, and the expected result. Check that
   > the proof would fail without the fix. If you find nothing, say what you
   > tried.

3. Reproduce each objection before accepting it.
4. Fix the real ones and rerun every check the fix touches. Answer the rest
   with the evidence that rules them out.
5. After a fix, review again with the original brief and the earlier findings.
6. Record who reviewed:
   `pullr.py note <repo> <key> --review "independent: <model>"` or
   `--review "self only"`.

The reviewer never pushes, comments, or edits your checkout.

## Evidence

Each finding with its reproduction and outcome: fixed, or ruled out and how.

## Stop or change course

- The objection is to the approach: go back to the playbook you came from.
- The same point is still disputed after two rounds: give the user both sides.
- Reviewing someone else's PR: report to the user and post nothing.

## Hand off

Findings by severity, what was tried without finding a problem, and whether the
review was independent or self only.
