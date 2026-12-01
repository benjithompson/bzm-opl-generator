# bzm-test-kit

Working, minimal tests for every Taurus executor that runs on BlazeMeter, and
the rules that make a test run on a BlazeMeter engine the first time.

Every example ran in BlazeMeter's own engine image and as a test on
BlazeMeter itself, at 1 user. See [`examples/README.md`](examples/README.md).

## Start here

| You want to | Read |
|---|---|
| Turn a Chrome extension recording into a test | [`docs/from-a-recording.md`](docs/from-a-recording.md) |
| Choose a tool (executor) for a new test | [`docs/executors.md`](docs/executors.md) |
| Know what BlazeMeter does to your YAML and files | [`docs/blazemeter-rules.md`](docs/blazemeter-rules.md) |
| Add CSV data, correlation, secrets, a location | [`docs/patterns.md`](docs/patterns.md) |
| Fix a failed run | [`docs/troubleshooting.md`](docs/troubleshooting.md) |
| Copy a working test | [`examples/`](examples/) |

## The short version

1. Start from the example for your tool. Change the host and the steps.
2. Keep one plain YAML document. Refer to files by bare name (`users.csv`).
   Use no spaces in file names.
3. Set the load in the YAML. `concurrency` is the total for all engines.
4. Name the location in the YAML: `locations: {<location-id>: 1}`.
5. Upload the YAML first (it becomes the main file), then every file it uses.
6. Run 1 user for 1 or 2 minutes before you scale it.

## Use it with an AI assistant

The kit holds instructions for Claude Code and for other agents that read
`AGENTS.md`:

- The **`bzm-test`** skill ([`.claude/skills/bzm-test/SKILL.md`](.claude/skills/bzm-test/SKILL.md))
  turns a recording or a script into a test, checks it against the rules,
  runs it, and gives you the upload list.
- The **`bzm-test-builder`** agent ([`.claude/agents/bzm-test-builder.md`](.claude/agents/bzm-test-builder.md))
  runs the skill as a subagent.

Open Claude Code in this folder and ask, for example:

```
Make a BlazeMeter load test from ~/Downloads/checkout.jmx for 200 users on
location harbor-0123456789abcdef01234567.
```

To use the skill in another project, copy `.claude/skills/bzm-test/` with
`docs/`, `examples/` and `tools/` beside it, or keep this folder and point to
it.

## Check a test in the engine image

```
tools/engine-check.sh examples/locust test.yml -o execution.0.hold-for=30s
```

The script runs the test folder in `blazemeter/v4` the way an engine does: all
files flat in `/tmp/artifacts`, then `bzt`. It needs Docker and about 10 GB of
free disk. [`tools/engine-local.yml`](tools/engine-local.yml) turns off the
engine services that call BlazeMeter; never upload it.

## Layout

```
docs/        rules and facts, one page per question
examples/    one folder per executor; each holds test.yml and its files
tools/       engine-check.sh and engine-local.yml
.claude/     the bzm-test skill and the bzm-test-builder agent
```

The full engine and Taurus internals behind `docs/` are in the repository
root: [`TAURUS_BZT_INTERNALS.md`](../TAURUS_BZT_INTERNALS.md) and
[`TAURUS_CLOUD_INTERNALS.md`](../TAURUS_CLOUD_INTERNALS.md).
