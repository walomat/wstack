# Bug

**Question:** what makes this fail, and what is the smallest change that stops
it?

## Do

1. Reproduce it on the current upstream base, through the surface users touch.
   Save the command and output.
2. Isolate the cause. List what could explain it, then run the check that rules
   out the most. For a regression, `git bisect` between a good and bad version.
3. Turn the reproduction into a test. Run it on the unfixed code and watch it
   fail for the right reason.
4. Make the smallest change at the cause. Leave refactors and formatting alone.
5. Commit, then run the test, the original reproduction, and the repo's checks.
   Compare with a baseline from before your change.

Keep the test in the PR if the repo tests that area. Otherwise use it as proof
and say so.

## Evidence

The failing output, the cause as one sentence with a file and line, and the
passing output from the committed branch.

## Stop or change course

- It doesn't reproduce after a real attempt: reject it, and record what you
  tried.
- It's already fixed on the base: reject it and point to the commit.
- Two fixes failed: the shared assumption is wrong. Test that before a third.
- The fix keeps growing or needs a product decision: ask.

## Hand off

What users saw, the cause, the fix, before and after output, and any check that
was already failing.
