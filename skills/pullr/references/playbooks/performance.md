# Performance

**Question:** what limits this, and does the change make a difference someone
would notice without changing the results?

## Do

1. Pick a workload that matches the complaint. Script it so it runs the same
   way each time.
2. Measure the base first. Same machine, build type, data, and cache state for
   both sides.
3. Profile to find the limit. Don't guess it from the source.
4. Prefer doing less work over doing the same work faster. Change one thing at
   a time.
5. Alternate base and fix for at least five runs each. Report the median and
   range.
6. Compare the outputs of both versions, and run the repo's tests.

## Evidence

The workload script, both sets of numbers with run counts, the profile that
names the limit, and the output comparison.

## Stop or change course

- The ranges overlap: call it no measurable difference and reject it.
- The output changed: it's a bug, not a speedup.
- You can't say why it got faster: keep measuring. One side may be skipping
  work or hitting a warm cache.
- The gain is real, but nobody waits on that path: reject it.

## Hand off

Before, after, spread, the limit you removed, the conditions, and what got
slower or bigger in exchange.
