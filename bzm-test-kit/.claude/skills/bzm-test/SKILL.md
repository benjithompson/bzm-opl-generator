---
name: bzm-test
description: Build or fix a BlazeMeter test. Use when turning a BlazeMeter Chrome extension recording (JMX, Selenium YAML, combined YAML) or an existing script (JMeter, Selenium, Playwright, Postman, Locust, Gatling, k6, pytest, Robot, JUnit, Mocha) into files that run on BlazeMeter; when writing or reviewing a Taurus YAML; or when a BlazeMeter or Taurus run fails.
---

# Build a BlazeMeter test

Paths are relative to the kit root (the folder that holds `AGENTS.md`).

The examples in `examples/` all ran in BlazeMeter's engine image. A new test
is always an example **adapted**, never a YAML written from memory: Taurus
docs on the web describe older versions, and several documented keys fail on
the engine.

The target is the **minimal** test: the fewest files and keys that run. Every
key you add is one the reader must understand.

## Steps

### 1. Classify the input

Name the input and the goal:

- Input: a JMX, a Selenium YAML, a combined YAML, a script in another tool, or
  only a description of the journey.
- Goal: **load** (performance test) or **functional** (does it work, one user).

Done when both are named. Ask the user only for what the files cannot tell you
and no default covers: the BlazeMeter location id, the names of secrets.

### 2. Pick the executor and copy its example

Use the "Choose" table in `docs/executors.md`. Copy the matching folder from
`examples/` into the output folder. Done when the copied files are in place
and the executor's section in `docs/executors.md` is read.

### 3. Adapt

- Replace the target host, the steps and the labels with the user's.
- For a recording, apply every check in `docs/from-a-recording.md` for its
  path (A, B or C): correlation, assertions, noise, data, locators.
- Add a pattern from `docs/patterns.md` only when the test needs it.
- Keep the YAML comment header to one or two lines that say what the test is.

Done when the files describe the user's journey and nothing else.

### 4. Check every rule

Check the files against each row of the rules table in
`docs/blazemeter-rules.md` (rules 1 to 12) and against the load-key table in
`docs/executors.md`. Done when every rule is checked and each failure is
fixed.

### 5. Run it

Run the test the most faithful way available, in this order:

1. `tools/engine-check.sh <folder> test.yml -o execution.0.hold-for=30s`
   (the engine image; needs Docker and about 10 GB of disk).
2. `bzt test.yml -o execution.0.concurrency=1 -o execution.0.hold-for=30s`
   on the workstation.
3. `bzt test.yml -lint` when nothing can run.

Done when the run ends with Taurus exit code 0 and the label table shows every
expected label with 100 % success, or when you can state exactly which level
ran and why a higher one could not. On a failure, use
`docs/troubleshooting.md`, fix, and run again.

Starting a test in the user's BlazeMeter account is a real write: do it only
when the user asks.

### 6. Hand over

Give the user:

- The folder, holding only the files the test needs.
- The upload list for BlazeMeter: the main file first (the YAML, or the JMX
  when there is no YAML), then every other file.
- The test type to create: Performance, or GUI Functional for a Selenium YAML
  with inline actions.
- The values still to fill in (location id, secret names), each named.
- What ran in step 5 and its result, and what did not run.

## Reference

| File | Holds |
|---|---|
| `docs/blazemeter-rules.md` | What BlazeMeter does to a YAML, the rules, the engine tools and versions, secrets, data across engines |
| `docs/executors.md` | Which executor, the load keys each honours, the facts that make each one fail |
| `docs/from-a-recording.md` | The three Chrome extension outputs and the fix list for each |
| `docs/patterns.md` | Snippets: location, CSV data, correlation, assertions, transactions, think time, secrets, throughput, Java version |
| `docs/troubleshooting.md` | Symptom, cause and fix for failed runs |
| `../TAURUS_BZT_INTERNALS.md`, `../TAURUS_CLOUD_INTERNALS.md` | The full Taurus and engine internals, with evidence. Read only when the docs above do not answer the question |
