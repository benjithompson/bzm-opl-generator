# bzm-test-kit

A knowledge base and working examples for tests that run on BlazeMeter's
Taurus engines. Every example in `examples/` ran in BlazeMeter's engine image
and on BlazeMeter, at 1 user.

- To build or fix a test, follow `.claude/skills/bzm-test/SKILL.md` (the
  `bzm-test` skill; the `bzm-test-builder` agent runs it).
- `docs/` holds the rules and facts the skill points to. The full internals
  they were drawn from are `../TAURUS_BZT_INTERNALS.md` and
  `../TAURUS_CLOUD_INTERNALS.md`.

## Changing the kit

- An example holds only the files its test needs: `test.yml` plus the script
  or data files. Its target is `https://blazedemo.com`, BlazeMeter's demo
  site, at 1 or 2 users, with think time (the site answers HTTP 429 to
  requests sent with no pause).
- Prove each changed example in the engine image with
  `tools/engine-check.sh examples/<name> test.yml -o execution.0.hold-for=20s`,
  and update the result table in `examples/README.md`.
- A fact in `docs/` carries its mark: **M** read in the engine code or image,
  **L** seen in a live run, **D** documentation only, **I** inferred. Keep
  one home per fact and point to it from elsewhere.
- Write docs in ASD-STE100 Simplified Technical English: short sentences,
  active voice, one idea per sentence.
