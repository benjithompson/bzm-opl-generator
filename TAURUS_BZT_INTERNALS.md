# Taurus (bzt) internals

How Taurus (`bzt`) turns a YAML file into a test run, for every executor it
supports, read from the Taurus code inside BlazeMeter's engine image. Use this
file to write a Taurus YAML that runs: the exact keys, their defaults, what each
executor honours or ignores, the tool and library versions that are present,
and what changes when BlazeMeter runs the YAML.

[TAURUS_CLOUD_INTERNALS.md](TAURUS_CLOUD_INTERNALS.md) describes the engine
container around Taurus (launcher, results upload, CA trust, network, secrets).
This file describes Taurus itself and the YAML author's view.

## Evidence and scope

| Item | Value |
|---|---|
| Code read | `bzt` in `blazemeter/v4:2.4.540-reduced` (`/usr/local/lib/python3.12/dist-packages/bzt`): PyPI 1.17.1 plus later upstream commits (git `cd0fbd28`). `bzt/modules/jmeter.py`, `bzt/jmx/*` and `bzt/requests_model.py` are byte-identical to PyPI 1.17.1 |
| BlazeMeter add-ons read | `bztcloud`, `bztcustom`, `pyscripts` (Taurus-Cloud 1.24.541) |
| Image contents | file listings of every layer; small files extracted (package versions from `dist-info`, `package.json`, dpkg status, jar class versions) |
| Live evidence | one JMX run on a private location, 2026-10-01 (engine 2.4.533), described in TAURUS_CLOUD_INTERNALS.md |
| Docs compared | https://gettaurus.org/docs/Index/ and the sources in https://github.com/Blazemeter/taurus (`site/dat/docs/*.md`); BlazeMeter help center pages named in [Part 5](#part-5-running-a-taurus-yaml-in-blazemeter) |
| Read on | 2026-10-01 |

Marks:

- **M** (measured): read in the code or the image. A citation `file:line` is
  relative to `dist-packages/` unless it says otherwise.
- **L** (live): seen in the live run.
- **D** (docs): stated by the documentation only.
- **I** (inferred): reasoned, not observed.

Where the docs and the code disagree, the code wins. Each part ends with its
list of disagreements. The docs describe Taurus 1.16 in places (for example,
the JMeter default version 5.4.2 and Mocha v4).

Not run: no executor was started for this file except JMeter on BlazeMeter.
Every claim about another executor's run-time behaviour is from code.

## Which executor to use

Every executor that `bzt/resources/10-base-config.yml` registers, plus the
BlazeMeter add-on. "Requests" means the scenario can list `requests` instead of
a `script`.

| Executor | Tool and version in the image | Runtime | Requests | Use | Notes for BlazeMeter engines |
|---|---|---|---|---|---|
| `jmeter` | Apache JMeter 5.5 (default) and 5.6.3, `/shared/.bzt/jmeter-taurus/<v>` | Java 8 (default `java`) | yes, HTTP, plus gRPC and MQTT (plugins download) | load, functional | The version comes from the UI. The heap comes from `settings.env.JVM_ARGS`. `dynjmx` rewrites thread groups. [Part 2](#part-2-jmeter) |
| `gatling` | Gatling 3.9.5 bundle | Java 8 | yes (Scala generated) | load | Other versions download; 3.11 and later need Maven and the network |
| `locust` | Locust 2.46.6 | Python 3.12.3 | yes (no extractors, no PATCH) | load | One engine runs one Locust process |
| `molotov` | Molotov 2.6 | Python 3.12.3 | no | load | |
| `apiritif` | Apiritif 1.1.3 (nose2 0.16.0) | Python 3.12.3 | yes (HTTP or Selenium actions) | load, functional | |
| `selenium` | wrapper; Python selenium 4.49.0, Chrome 154.0.8037.57 + chromedriver 154.0.8037.57, Firefox 156.0 + geckodriver 0.37.1 | depends on the runner | yes (through apiritif) | functional, GUI load | Xvfb always runs. Use `executor: selenium`, not `apiritif`, so the drivers are on PATH |
| `pytest` | pytest 9.1.1, pytest-xdist 3.8.0 | Python 3.12.3 | no | functional, light load | |
| `robot` | Robot Framework 7.5, SeleniumLibrary 6.9.0 | Python 3.12.3 | no | functional | |
| `junit` | JUnit 4.13.2 and 5.10.3, taurus-java-helpers 1.27 | Java 8 (run), JDK 25 `javac` | no | functional, light load | No Selenium jars in the image: bring them |
| `testng` | TestNG 7.10.2 | Java 8 (run) | no | functional | **Fails on Java 8**: TestNG 7.10 classes are version 55 (Java 11). Switch Java first |
| `mocha` | Mocha 11.7.5, selenium-webdriver 4.23.0 | Node 20.20.2 | no | functional | No concurrency |
| `newman` | Newman 6.2.2 | Node 20.20.2 | no | functional (API) | Only `iterations` |
| `playwright` | @playwright/test 1.63.0; Chromium 153, Firefox 155, WebKit 26.6 | Node 20.20.2 | no | functional, light load | Frozen offline store; your `package.json` pin is replaced |
| `remote-playwright` | Taurus Bridge | remote host | no | functional | Needs `BRIDGE_URL` |
| `playwright-wait` (BlazeMeter) | charmander started by BlazeMeter | — | no | GUI functional | BlazeMeter selects it; never write it |
| `nunit`, `xunit` | .NET SDK 8.0.423; runner restores NUnit 4.1.0 / xUnit 2.7.0 from NuGet | .NET 8 | no | functional | Likely broken on BlazeMeter engines (I): NuGet restore at run time into a root-owned directory |
| `k6` | k6 2.3.0 | native | no | load | Stage bug with `ramp-up`; exit code not checked |
| `ab` | ApacheBench 2.3 (apache2-utils 2.4.58) | native | yes (first request, GET only) | load | No response codes in results |
| `siege` | Siege 4.0.7 | native | yes (URLs only) | load | No ramp-up; no error text |
| `tsung` | Tsung 1.7.0 on Erlang 25.3 | Erlang | yes (HTTP, no TLS) | load | `concurrency` is an arrival rate per second |
| `external-results-loader` | none | — | — | import a results file | |

Not present: an `rspec` executor (a `.rb` script fails), Edge, IE, Opera,
Safari, Appium, the Android SDK, Mono, Selenium Java jars. M

## The shape of a Taurus YAML

```yaml
execution:                 # what to run, with what load (BlazeMeter replaces this list)
- executor: jmeter         # default: settings.default-executor (jmeter)
  scenario: main           # a name in scenarios, an inline dict, or a script path
  concurrency: 10
  ramp-up: 1m
  hold-for: 5m
  # iterations, throughput, steps, locations, files, env, criteria

scenarios:                 # what each virtual user does
  main:
    script: test.jmx       # or: requests: [...]

modules:                   # per-module settings (tool version, properties, paths)
  jmeter:
    version: 5.6.3

settings:                  # engine-wide settings (env, artifacts-dir, check-interval)
  env:
    HOST: example.com

reporting:                 # reporters (appends to the defaults final-stats, console)
- module: passfail
  criteria: [avg-rt>2s for 30s]

services:                  # helpers that run beside the test (shellexec, monitoring, ...)
- module: shellexec
  prepare: [echo start]
```

Write it as one plain YAML document. BlazeMeter's launcher reads the uploaded
file with `yaml.safe_load` and silently empties it when that fails (several
`---` documents, a custom tag). See [Part 5](#part-5-running-a-taurus-yaml-in-blazemeter).

## Part 1: Taurus core

Paths are relative to `bzt/` unless they name `bztcloud/`, `bztcustom/` or
`pyscripts/`.

### 1.1 Command line and exit codes

The entry points are `bzt` (console script → `bzt.cli:main`) and
`python -m bzt`. Usage: `bzt [options] [configs] [-aliases]` (M `cli.py:642-656`).

| Flag | Effect |
|---|---|
| `-l/--log FILE` | Log file. The default is a temp `bzt_*.log`, moved to `<artifacts>/bzt.log` (M `cli.py:104-108,144-165`) |
| `-o/--option path=value` | Override, repeatable (see 1.3.4) |
| `-q/--quiet` | The console shows WARNING and up |
| `-v/--verbose` | DEBUG on the console; forces `settings.verbose: true` (M `cli.py:204-210`) |
| `-n/--no-system-configs` | Skips `/etc/bzt.d`, the package base configs and `~/.bzt-rc` (M `cli.py:167-184`) |
| `-<alias>` | A short option longer than 2 characters is a `cli-aliases` name (M `cli.py:630-634`) |

Positional arguments that end in `.jmx` become `{executor: jmeter, scenario:
{script: X}}`. Arguments that end in `.jtl` become `external-results-loader`
with `data-file: X`. A URL becomes a JMeter load test: hold 2m,
`retrieve-resources: false`, timeout 5s (M `cli.py:361-485`).

Built-in aliases (M `resources/10-base-config.yml:111-163`):

| Alias | Merges |
|---|---|
| `-cloud` / `-local` | `provisioning: cloud` / `local` |
| `-detach` | `modules.cloud.detach: true` |
| `-locations` | `modules.cloud.dump-locations: true`, `provisioning: cloud` |
| `-func` | `modules.console.disable: true`, `settings.aggregator: functional-consolidator` |
| `-gui` | `modules.jmeter.gui: true` |
| `-install-tools` | `services: [install-checker]` |
| `-report` | `reporting: [blazemeter]` |
| `-public` | `modules.blazemeter.public-report: true` |
| `-sequential` | `modules.local.sequential: true` |
| `-lint` | `cli.linter.lint-and-exit: true` |
| `-nolint` | `cli.linter.disable: true`. The CLI never reads `disable`, so this alias has no effect (M `cli.py:212-229`) |

Exit codes (M `cli.py:309-318`, `__init__.py:67-91`). Only the first exception
sets the code.

| Code | Cause |
|---|---|
| 0 | Normal end, or `NormalShutdown` (`-lint` with no warnings, `install-checker` done) |
| 1 | Any other exception: `TaurusConfigError`, `ToolError` (including "Empty results, most likely … failed", `modules/provisioning.py:160-165`), a failed shellexec task, `TaurusInternalException`, network errors, a plain `KeyboardInterrupt` |
| 2 | `ManualShutdown` (`engine.interrupted`, `engine/engine.py:307-308`) |
| 3 | `AutomatedShutdown`: a pass/fail criterion with `fail: true` triggered (1.7.2) |

The SIGINT/SIGTERM handler that turns a signal into `ManualShutdown` is
installed only under `if __name__ == "__main__"` in `cli.py:689-692`. Neither
`bzt` nor `python -m bzt` installs it. Ctrl-C then gives `KeyboardInterrupt`
(exit 1), and SIGTERM kills the process without a graceful shutdown (M; I for
the SIGTERM effect). On BlazeMeter the launcher, not bzt, handles signals
(TAURUS_CLOUD_INTERNALS).

`CLI.perform` order: shorthands → configure (configs, aliases, `-o`, artifacts
dir, PYTHONPATH, env evaluation) → move the log → lint → `engine.prepare()` →
`engine.run()`. `engine.post_process()` always runs, in `finally` (M
`cli.py:247-307`).

### 1.2 Engine lifecycle

| Stage | Module order | Notes |
|---|---|---|
| prepare | aggregator → services → provisioning (which prepares each executor) → reporters | M `engine/engine.py:217-221`. `unify_config` runs first: it sets each execution's `executor` from `settings.default-executor` and turns string items in `reporting`, `services` and `modules` into dicts (`engine.py:151-178`). Reporters prepare after executors, so `passfail` can attach to `executor.reader` |
| startup | services → aggregator → reporters → provisioning | M `engine.py:229`. `Local.startup` only computes delays. Executors start on the first check tick (`modules/provisioning.py:74-106`) |
| check loop | provisioning → aggregator → services → reporters, every `check-interval` | M `engine.py:279-309`. The loop ends when any module's `check()` returns True, after it has checked all modules. `Local.check` returns True only when every executor has finished (`provisioning.py:108-130`) |
| shutdown | provisioning → aggregator → reporters → services | Only modules that started (M `engine.py:311-338`). The engine creates the `GRACEFUL` flag file; the env var `GRACEFUL` gives children its path |
| post_process | provisioning → aggregator → reporters → services | Only modules that prepared. Services are last "because of shellexec" (M `engine.py:340-370`) |

`engine.stopping_reason` holds the first exception. `settings.check-interval`
defaults to 1 s (M `engine.py:81,214-215`).

### 1.3 Configuration files and syntax

#### 1.3.1 Load order

1. Base configs: every file in `/etc/bzt.d/` plus every file that a package's
   `bzt-configs.json` lists, sorted together by basename (M
   `engine.py:549-561`, `__init__.py:94-109`).
2. `~/.bzt-rc`, created from `resources/base-bzt-rc.yml` if missing (M
   `cli.py:172-181`).
3. The command-line configs, in order.
4. `included-configs`, merged recursively until none remain. A name already
   loaded is skipped. URLs are downloaded (M `engine.py:129-135,519-534`).
5. CLI aliases, then `-o` overrides, after all files (M `cli.py:187-195`).
6. Env evaluation (1.3.5).

The engine writes the effective config to `<artifacts>/effective.yml|json`,
masking keys that end in `password`, `secret` or `token` (M
`engine/dicts.py:228-261`). The merged user configs go to `merged.yml|json`,
and the input files are copied to the artifacts directory (M
`engine.py:439-449`).

#### 1.3.2 Parsing

- A file is read as YAML with `safe_load_all`. Several `---` documents in one
  file merge in order. Each document must be a mapping. If YAML parsing fails
  and the text starts with `{`, the file is read as JSON (M
  `dicts.py:178-199`). BlazeMeter's launcher does not accept several documents
  (Part 5).
- Leading tabs become 4 spaces, with a warning (M `dicts.py:273-285`).

#### 1.3.3 Merge rules (`BetterDict.merge`, M `utils.py:333-399`)

| Situation | Result |
|---|---|
| dict into dict | Deep merge |
| list into list | **Append** |
| `$key: [...]` | Element-wise merge: dict items at the same index deep-merge, other items replace, extra items append |
| `~key: value` | Replace the old value |
| `^key: anything` | Delete the key |
| scalar | Replace |
| list over a non-list | Replace, silently (`utils.py:381-383`) |

So `reporting` and `services` lists from every file accumulate. To drop the
default `final-stats` and `console`, write `~reporting:`. Do not do that on
BlazeMeter (Part 5).

#### 1.3.4 `-o` overrides (M `cli.py:488-604`)

- A dotted path. Integer parts index lists, lists grow as needed, `-1` appends.
- The value is parsed as YAML: `-o settings.verbose=true` gives a bool.
- `-o path.^key=` deletes a key or list index. `-o path.*key=v` sets every
  `key` in that subtree.

```
bzt test.yml -o execution.0.concurrency=20 -o modules.jmeter.properties.foo=bar -o settings.env.HOST=example.com
```

#### 1.3.5 Environment variables in the config (M `engine.py:759-797`, `environment_helpers.py`)

- The values of `settings.env` are expanded against the OS environment
  (`os.path.expandvars`, two passes).
- Then each string value anywhere in the config has `${NAME}` replaced **only
  when NAME is a key of `settings.env`**, or is `TAURUS_ARTIFACTS_DIR`. An
  unknown `${…}` stays as it is, so JMeter `${var}` is safe. Keys are not
  processed.
- To use an OS variable in the config, declare it first:
  `settings: {env: {HOST: "${HOST}"}}` (I, from the code above).
- All `settings.env` entries are exported to `os.environ`. A `null` value unsets
  the variable. `TAURUS_ARTIFACTS_DIR` is always exported.
- `execution[].env` is per executor and is also OS-expanded (M
  `engine/modules.py:432`).

#### 1.3.6 `settings` keys

| Key | Default | Meaning |
|---|---|---|
| `artifacts-dir` | `%Y-%m-%d_%H-%M-%S.%f` (strftime, relative to cwd) | M `engine.py:57,428-431`. Env-expanded |
| `check-interval` | `1` (s) | Engine loop period |
| `default-executor` | `jmeter` | M `10-base-config.yml:170` |
| `aggregator` | `consolidator` | `functional-consolidator` selects functional mode. Empty means no aggregator (M `engine.py:708-715`) |
| `env` | `{OBJC_DISABLE_INITIALIZE_FORK_SAFETY: "YES"}` | 1.3.5 |
| `verbose` | `false` | |
| `proxy` | none | `address`, `username`, `password`, `nonProxy`, `ssl-cert` (default `true` = verify; a CA path or `false`), `ssl-client-cert`. Used for Taurus downloads and API calls, not by load tools (M `utils.py:1271-1308`). With env `APPLY_PROXY_SETTINGS=true`, Taurus reads `HTTP(S)_PROXY` and `NO_PROXY` |
| `check-updates` | `true` | Calls gettaurus.org (M `engine.py:140-147,723-757`) |
| `ramp-up-exclude` | unset | Leaves the first max(`ramp-up`) seconds out of the cumulative KPIs (M `modules/aggregator.py:1051-1083`) |

Top-level keys the linter accepts: `cli`, `cli-aliases`, `execution`,
`install-id`, `modules`, `provisioning`, `reporting`, `scenarios`, `settings`,
`services`, `version`, `locations`, `locations-weighted`, `included-configs`
(M `linter.py:245-249`).

#### 1.3.7 `modules`

`modules.<alias>` holds `class` plus that module's settings. A string value is
the class name (M `engine.py:176-178,461-506`). A module receives `settings`
(= `modules.<alias>`) and `parameters` (= its item in `reporting`, `services`
or `execution`). Each module reads some keys from one and some from the other;
the tables below say which. Reporters and services accept `run-at:
<provisioning>` and run only when it matches (M `engine/modules.py:90-99`).

#### 1.3.8 Linter (M `cli.py:212-229`, `linter.py`)

The linter runs on every start and logs warnings. `cli.linter.lint-and-exit:
true` turns warnings into an error (exit 1); with no warnings it ends with exit
0. Settings: `warn-on-unfamiliar-fields` (false), `ignored-warnings: [ids]`.
Checks: `single-execution`, `execution-non-list`, `no-scenario`,
`possible-typo`, `scenario-non-dict`, `undefined-scenario`,
`no-script-or-requests`, `script-and-requests`, and a JMeter scenario key typo
check.

### 1.4 `execution` keys (all executors)

`execution` is a list; a single dict is wrapped in a list (M `engine.py:152-155`).

| Key | Type / default | Notes |
|---|---|---|
| `executor` | alias; default `settings.default-executor` | |
| `scenario` | name in `scenarios`, inline dict, or a path to a script | An inline dict or path is stored as `scenarios[<script basename>]`, or `autogenerated_<md5>` (M `engine/modules.py:280-311`) |
| `concurrency` | int, or `{<provisioning>: int}` | A scalar becomes `{<current provisioning>: v}` (M `modules.py:338-345`) |
| `throughput` | number, or per-provisioning dict | Base `get_load()` truncates it to an int (`0.5` → 0). JMeter keeps floats and `${__P()}` strings (M `modules.py:368-379`, `modules/jmeter.py:117-159`) |
| `ramp-up` | time | duration = ramp-up + hold-for |
| `hold-for` | time | |
| `iterations` | int | Default: **0 (infinite) when a duration is set, otherwise 1** (M `modules.py:391-395`) |
| `steps` | int | Validated as a number; the executor interprets it |
| `delay` | time | Start offset under `local` provisioning |
| `start-at` | `"%Y-%m-%d %H:%M:%S"`, `"%Y-%m-%d %H:%M"`, `"%H:%M:%S"`, `"%H:%M"` | Added to `delay` (M `provisioning.py:42-66`) |
| `files` | list | Extra files. Only cloud provisioning uses it (uploads them) |
| `env` | dict | Executor process environment |
| `criteria` | pass/fail list | Attached to this executor's reader |
| `locations`, `locations-weighted` | | Cloud only (Part 5) |

Base `get_load()` raises `TaurusConfigError` for a non-numeric concurrency,
throughput, steps or iterations; JMeter only warns (M `modules.py:397-408`).

**Time format** (`dehumanize_time`, M `utils.py:217-262`): `<num><unit>`
pieces are summed, for example `1h30m10s500ms`. Units: `ms`, `s` or none
(seconds), `m`, `h`, `d`, not case-sensitive. `inf` works.

**Byte format** (`get_bytes_count`, M `utils.py:265-292`): one piece, units
`b`, `k`/`kb`/`kib`, `m`/`mb`/`mib` (1024-based). There is no G.

**Provisioning `local`** (`modules.local`, M `provisioning.py:74-130`):
`sequential: false` (true = one executor at a time), `capacity: unlimited`.
An executor that ends with no results makes post_process raise `ToolError`
(exit 1).

**Provisioning `cloud`** sends the config to BlazeMeter from a workstation
(Part 5). A BlazeMeter engine always runs `local`.

### 1.5 Scenario model (common part)

`scenarios: {name: {...}}`. A scenario has `script` or `requests`, not both.
`script` is found as given, then relative to each config file's directory, or
downloaded if it is an http(s) URL (M `engine.py:508-547`). A SoapUI project
(`.xml` with `con:soapui-project`) becomes requests; `test-case` selects the
case (M `modules.py:250-266,313-336`).

#### 1.5.1 Scenario-level keys

| Key | Meaning | Read by (grep of `modules/`, `jmx/`) |
|---|---|---|
| `script` | Script path | all script executors |
| `requests` | List of requests or blocks | jmeter, gatling, locust, selenium/apiritif, ab, siege, tsung |
| `headers` | dict, under request headers | jmeter, gatling, locust, apiritif, ab, siege, tsung |
| `variables` | dict | jmeter, apiritif, siege, robot |
| `data-sources` | path string or `{path, delimiter, loop, …}`. `loop` defaults to true, or false in functional mode. `delimiter: tab` gives a tab (M `engine/dicts.py:100-116`) | jmeter, gatling, apiritif, selenium |
| `think-time` | constant, or `uniform(a,b)`, `gaussian(a,b)`, `poisson(a,b)` (M `utils.py:2088-2100`). Only JMeter uses the distribution; the others take the first number | jmeter, gatling, locust, tsung, siege, molotov, apiritif, mocha |
| `timeout` | time | jmeter, ab, locust, tsung, gatling, apiritif |
| `keepalive` | bool | jmeter, ab, locust, apiritif |
| `default-address` | base URL | jmeter, gatling, locust, tsung, apiritif |
| `base-path` | URL prefix | apiritif only |
| `follow-redirects`, `store-cookie`, `retrieve-resources` | | jmeter; gatling and apiritif for some |
| `criteria` | scenario-level pass/fail | all |
| `protocol` | `http` (default), `mqtt`, `grpc` | jmeter |

#### 1.5.2 Request keys parsed by the core (`HTTPRequest`, M `requests_model.py:78-165`)

| Key | Default / rule |
|---|---|
| `url` | Required. A plain string item means `{url: …}` |
| `label` | the URL |
| `method` | `GET`; upper-cased unless it holds `${}` |
| `headers` | merged over the scenario headers |
| `body` | str or dict. With `body-file` too, `body` wins |
| `body-file` | The flat parser reads the file. The hierarchical parser (JMeter, Gatling, Apiritif) keeps the path; Apiritif then ignores it |
| `keepalive`, `timeout`, `follow-redirects`, `think-time` | per request; `think-time` falls back to the scenario |
| `upload-files` | `[{param, path, mime-type}]`. POST needs `param`; PUT keeps only the first file |
| `content-encoding` | |

Assertions, extractors and `jsr223` are executor-specific (Parts 2–4).

#### 1.5.3 Logic blocks (`HierarchicRequestParser`, M `requests_model.py:324-398`)

| Block | Syntax |
|---|---|
| if | `{if: "<cond>", then: [...], else: [...]}` |
| once | `{once: [...]}` |
| loop | `{loop: N\|forever, do: [...]}` |
| while | `{while: "<cond>", do: [...]}` |
| foreach | `{foreach: "item in collection", do: [...]}` |
| transaction | `{transaction: name, do: [...], include-timers: bool}` |
| include-scenario | `{include-scenario: name}`; mutual recursion is an error |
| action | `{action: pause\|stop\|stop-now\|continue, target: current-thread\|all-threads, pause-duration: time}` |
| set-variables | `{set-variables: {k: v}}` |
| setup / teardown | `{setup: [...]}`, `{teardown: [...]}` |

Which executor supports which block:

| Executor | Blocks |
|---|---|
| JMeter | all except `setup`/`teardown`, which crash the build (Part 2) |
| Gatling | `set-variables`, `include-scenario` (others I: see Part 4) |
| Apiritif / Selenium (HTTP) | `transaction`, `include-scenario`, `set-variables`, `setup`, `teardown`; others are skipped or fail. Selenium actions have their own `if`, `loop`, `foreach` (Part 3) |
| ab, locust, siege, tsung | flat parser: `transaction` is flattened; any other block fails with "Wrong request" (M `requests_model.py:292-321`) |
| k6, molotov, pytest, robot, newman, junit, testng, mocha, nunit, xunit, playwright | `script` only |

### 1.6 Services

`services:` items are strings or dicts with `module`. Singleton modules merge
repeated entries into one, with a warning (M `engine.py:686-701`).

#### 1.6.1 `shellexec` (M `modules/shellexec.py`)

Stages: `prepare`, `startup`, `check`, `shutdown`, `post-process`, each a list
of task dicts or command strings. Settings: `modules.shellexec.env`,
`modules.shellexec.default-cwd`.

| Task key | Default |
|---|---|
| `command` | Required; runs with `shell=True` |
| `background` | false |
| `ignore-failure` | false. A non-zero exit raises (exit 1) |
| `out`, `err` | Default: logged. A background task writes `<artifacts>/shellexec_<stage>_<i>.out/.err` |
| `cwd` | the cwd where bzt started; `artifacts-dir` selects the artifacts directory |
| `env` | per task; `PYTHONPATH` gets the working directory |
| `run-at` | item level (1.3.7) |

- A `check` task starts on the first check tick only and does not run again
  (M `shellexec.py:109-116,175-182`).
- Background tasks that still run are killed at shutdown.
- `shutdown` and `post-process` tasks get `TAURUS_EXIT_CODE` and
  `TAURUS_STOPPING_REASON` (M `shellexec.py:135-149`).

```yaml
services:
- module: shellexec
  prepare:
  - mkdir -p data
  post-process:
  - command: echo "rc=$TAURUS_EXIT_CODE" > rc.txt
    cwd: artifacts-dir
```

#### 1.6.2 `monitoring` (singleton, M `modules/monitoring.py`)

Each key under the service item is a client type with a list of configs. The
base config always adds a `local` client.

| Client | Keys |
|---|---|
| `local` | `metrics` (`cpu`, `mem`, `bytes-sent`, `bytes-recv`, `disk-read`, `disk-write`, `disk-space`, `engine-loop`, `conn-all`), `interval`, `logging` (writes `local_monitoring_logs.csv`), `label`. CPU and memory are relative to the container's cgroup limits (M `monitoring.py:625-684`) |
| `server-agent` | `address` `host[:port]` (4444), `metrics` (PerfMon names), `interval` 1s, `logging`, `label`. A failed connect raises (M `monitoring.py:772-836`) |
| `graphite` | `address`, `metrics`, `timeout` 5s, `interval` 5s, `from`, `until`, `logging`, `label` |

#### 1.6.3 Other services

| Service | Behaviour |
|---|---|
| `virtual-display` (singleton) | `width` 1024, `height` 768 from the service item. Starts Xvfb with PyVirtualDisplay 3.0 (M `services.py:509-563`). BlazeMeter starts it on every run (L) |
| `unpacker` | `files: [a.zip]`; extracts into the artifacts directory (M `services.py:228-248`) |
| `pip-install` | `packages: [name, "name==1.2", {name, version}]`, `temp` (true = `<artifacts>/python-packages/<pyver>`, deleted after; false = `~/.bzt/python-packages/<pyver>`). Runs `python -m pip install -t <dir>`. **Downloads from PyPI.** A pip failure is only logged (M `services.py:46-188`) |
| `install-checker` | Installs every module's tools, then exits 0 (M `services.py:251-296`) |
| `appium`, `android-emulator` | Install Appium (npm, pip) or need the Android SDK. Neither is in the image |
| `jmx-rampup` | Live concurrency change for JMeter (Part 2.7). Off by default (`10-base-config.yml:84-86`) |

### 1.7 Reporters

`reporting:` items are strings or dicts with `module`. The base default is
`[final-stats, console]`.

#### 1.7.1 `final-stats` (keys on the reporting item, M `modules/reporting.py:82-124`)

| Key | Default |
|---|---|
| `summary` | true |
| `percentiles` | true |
| `summary-labels` | **true** (docs: false) |
| `failed-labels` | false |
| `test-duration` | true |
| `dump-xml`, `dump-csv` | none: paths for KPI dumps |
| `report-tests` | `failed` (functional mode) |
| `print-stacktrace` | true (functional) |

#### 1.7.2 `passfail` (M `modules/passfail.py`)

Criteria come from `reporting[].criteria` (global), `execution[].criteria` and
`scenarios.X.criteria`. Each is a list, or a dict whose key becomes `message`.

Short form (regex `passfail.py:428-462`):

```
[message:] subject [of label] cond threshold [for|within|over timeframe] [, stop|continue [as failed|non-failed]]
```

| Subject | Value |
|---|---|
| `avg-rt`, `avg-lt`, `avg-ct`, `stdev-rt` | seconds |
| `p<N>` (`p90`, `p99.9`) | percentile; **the level must be in the aggregator's `percentiles`, or it is 0 and never triggers** (M `passfail.py:382-386`) |
| `hits`, `bytes`, `concurr*` | counts |
| `succ*`, `fail*` | count or `%` of hits |
| `rc<glob>` (`rc5??`, `rc404`) | count or `%` of matching codes |

- Conditions: `>`, `<`, `>=`, `<=`, `=`, `==`. Spaces around them are allowed.
- `for` (default): the condition holds every second for `timeframe`. `within`:
  window average (or sum for counts), triggers at once. `over`: like `within`,
  but needs the full window.
- **No timeframe**: cumulative, checked only in post_process; it cannot stop
  the test early.
- `stop, fail` (default) → exit 3. `stop as non-failed` → exit 0.
  `continue as failed` → the run continues, exit 3 at the end.
- Dict form: `subject`, `condition`, `threshold`, `logic`, `timeframe`,
  `label`, `stop`, `fail`, `message`, `class`. With `class:
  bzt.modules.monitoring.MonitoringCriteria`, the subject is
  `<monitoring label>/<metric>`, for example `local/cpu`.

```yaml
reporting:
- module: passfail
  criteria:
  - avg-rt of Login>800ms for 30s, stop as failed
  - fail>5% within 1m, continue as failed
  - p90>2s
  - class: bzt.modules.monitoring.MonitoringCriteria
    subject: local/cpu
    condition: '>'
    threshold: 90
    timeframe: 1m
```

On BlazeMeter engines `passfail` does nothing: BlazeMeter's run config sets
`modules.passfail.class: bzt.engine.Reporter` (L). Use BlazeMeter failure
criteria there (Part 5).

#### 1.7.3 Other reporters

| Reporter | Keys |
|---|---|
| `junit-xml` | `filename` (default `<artifacts>/xunit.xml`), `data-source`: `sample-labels` (default) or `pass-fail` |
| `console` | `modules.console.disable` (`auto` = off without a TTY), `screen` `console`/`gui`/`dummy`. Off in functional mode |
| `blazemeter` | `token`, `address`, `data-address`, `send-interval` 30s, `send-monitoring` true, `browser-open`, `public-report`, `report-name`, `artifact-upload-size-limit` 10 MB; item keys `test`, `project`, `upload-artifacts`, `send-data`. Without a token it uploads anonymously (M `modules/blazemeter/blazemeter_reporter.py:91-180`) |
| `influxdb-reporter` | `host` localhost, `port` 8086, `database`, `username`, `password`, `measurement`, `application`. An unreachable host fails the run at prepare |

### 1.8 Aggregator (`consolidator`) and KPIs

Settings in `modules.consolidator` (M `modules/aggregator.py:871-968`):

| Key | Default |
|---|---|
| `percentiles` | `[0.0, 50.0, 90.0, 95.0, 99.0, 99.9, 100.0]` |
| `generalize-labels` | 500: fuzzy-merges similar labels once there are many; 0 = off |
| `ignore-labels` | `["ignore"]`: **prefix match**, not a glob (M `aggregator.py:728`) |
| `max-error-variety` | 100 |
| `min-buffer-len` / `max-buffer-len` | 2s / `inf` |
| `extend-aggregation` | unset; true splits each label into `success`, `jmeter_errors`, `http_errors` |
| `collect-error-response-bodies` | false; `error-response-bodies-limit` 10; `-size-limit` 10240 |

KPIs per label and second (`KPISet`, M `aggregator.py:206-251`): hits,
concurrency, `succ`, `fail`, `avg_rt`, `stdev_rt`, `avg_lt`, `avg_ct` (seconds),
`bytes`, `perc` (map `"90.0"` → s), `rc`, `errors` (`msg`, `cnt`, `rc`, `type`
0 error / 1 assert / 2 subsample, `urls`). Label `''` is the total. Readers
buffer samples by second and release them after the buffer length, so live data
lags the run.

### 1.9 Tool installation

- Each executor checks its tool in prepare and installs it if missing
  (`RequiredTool`, M `utils.py:1516-1600`). A tool that is not installable
  raises `ToolError`.
- Tool homes are under `~/.bzt/` (`/shared/.bzt` on BlazeMeter):
  `jmeter-taurus/{version}`, `gatling-taurus/{version}`, `selenium-taurus/…`,
  `newman`, `playwright`, `python-packages/<py-version>`.
- PYTHONPATH = existing + `<artifacts>/python-packages/<ver>` +
  `~/.bzt/python-packages/<ver>` (M `engine.py:98-114`).
- `modules.<x>.dry-install: true` skips installs for Python tools.
- Offline: env `TAURUS_DISABLE_DOWNLOADS=<any>` makes every download raise.
  Without it, a download fails with a network error. A missing tool fails
  prepare (exit 1). Other run-time network calls: an http(s) `script` or
  `included-configs`, `check-updates`, `pip-install`, `appium`, JMeter plugins.

### 1.10 The core under BlazeMeter

`python -m bzt taurus-custom-config.yml taurus-original-config.yml
/usr/local/bztcloud/final-overrides.yml` in `/tmp/artifacts`, as UID 1337 (L).

| Item | Under BlazeMeter |
|---|---|
| Base configs | `10-base-config.yml`, `bztcustom/30-custom.yml`, `bztcloud/50-bztcloud.yml`, `/etc/bzt.d/50-jmeter-plugins-all.yml`, `90-artifacts-dir.json` (`settings.artifacts-dir: /tmp/artifacts`), `99-zinstallID.json`; `/shared/.bzt-rc` is all comments (L) |
| CLI | Fixed: no `-o`, no aliases |
| `execution` | **Removed from the uploaded YAML** (`pyscripts/utils.py:353-364`) and from every `included-configs` file (`:306-315`). BlazeMeter generates it. Scenario-level `criteria` survives, but `passfail` is a no-op |
| `provisioning` | Forced to `local` by `final-overrides.yml` |
| Merge order | The uploaded YAML loads **after** BlazeMeter's custom config, so its keys win (Part 5) |
| `settings.check-updates` | false |
| `settings.artifacts-dir` | `/tmp/artifacts`. Do not change it: Jetpack and the uploaders read that path |
| `settings.env` | Holds `JVM_ARGS` (JMeter heap), `TAURUS_*_INDEX/TOTAL`, `TAURUS_JMETER_DISABLE_AUTO_DETECT`, and secrets for non-JMeter executors (L; M `pyscripts/utils.py:242-269`) |
| Reporters | `final-stats`, `console` (disabled), `ldjson-results` (read by Jetpack), `blazemeter` with `send-data: false`; `passfail` class replaced by a no-op (L) |
| Services added | `monitoring`, `forced-headers`, `virtual-display` (Xvfb on every run), `cloud-utils`, `periodic-uploader`, `initial-uploader`, `version-switch`, `secrets-folders-cleaner`, `timelimit`, `jmx-rampup`, `shellexec` (atop, Jetpack), `s3downloader`, a `shellexec` that unzips each `*.zip`, `final-notifier`, `dynjmx` (L, M `50-bztcloud.yml:98-134`) |
| Start gate | `cloud-utils.start-allow-limit: 1ms`, `delayed-start: false`: each engine starts on its own (L) |
| `timelimit` | `default-limit: 10080m`, `graceful-shutdown-delay: 604740s`: a 7-day backstop; the test duration and BlazeMeter's stop end the run (L) |
| Functional tests | `func-execution-overrider` merges `concurrency: 1`, `iterations: 1` into each execution (M `bztcloud/func_exec_overrider.py`) |
| `consolidator` | `generalize-labels: 1500` (L); `ignore-labels` becomes `['_#ignore*', '_#ignore']`, a prefix match, so labels starting with `_#ignore` are dropped and labels starting with `ignore` are now reported (M) |
| Root | Not available. Nothing in the core needs it |

### 1.11 Docs versus code (core)

1. `final-stats.summary-labels`: docs false, code **true** (`reporting.py:100`).
2. `consolidator.max-buffer-len`: docs `2h`, code `inf` (`aggregator.py:572`).
3. `rtimes-len`: in older docs; never read.
4. Pass/fail short form: docs say no spaces around the condition; the regex
   allows them (`passfail.py:439`).
5. Shellexec `check` tasks: the docs imply each tick; the code starts each once.
6. `-nolint` / `cli.linter.disable`: never read.
7. A list merged over a non-list: the docs say "with a warning"; it is silent.
8. Env substitution: OS variables are substituted only when declared in
   `settings.env`.
9. `throughput` fractions: truncated to int except for JMeter.
10. Signals: graceful exit 2 on Ctrl-C/SIGTERM only when `cli.py` runs as a
    script.

## Part 2: JMeter

`executor: jmeter`. Sources: `bzt/modules/jmeter.py`, `bzt/jmx/*.py`,
`bzt/requests_model.py`, BlazeMeter add-ons in `bztcloud/`.

### 2.1 What Taurus runs

Command line (M `jmeter.py:355-378`):

```
<path>/bin/jmeter -t <modified.jmx> -j jmeter.log -q jmeter-bzt.properties -n \
   [-G jmeter-bzt.properties -R host1,host2]   # only with execution.distributed
   [-S system.properties]                      # only with system-properties
   [<modules.jmeter.cmdline, split on spaces>]
```

- `-n` (non-GUI) is added unless `gui: true`.
- `bin/jmeter` sets `HEAP="-Xms1g -Xmx1g -XX:MaxMetaspaceSize=256m"` and runs
  `$JAVA_HOME/bin/java $ARGS $JVM_ARGS …`. `JVM_ARGS` comes after `HEAP`, and the
  JVM uses the last `-Xmx` (M `bin/jmeter:166,185,199`; I for "last wins").
  BlazeMeter sets `JVM_ARGS` (2.7).

Files in the artifacts directory (M `jmeter.py:225,291-292,311,348,546-562,618-627`):

| File | Content |
|---|---|
| `jmeter.log`, `jmeter.out`, `jmeter.err` | JMeter log, stdout, stderr |
| `jmeter-bzt.properties`, `system.properties` | the `-q` and `-S` files |
| `kpi.jtl` | CSV results |
| `error.jtl` or `trace.jtl` | XML results |
| `modified_<name>.jmx` | the JMX that runs (beside the original in script mode) |
| `requests.jmx` | requests mode only |

Order in `prepare()` (M `jmeter.py:215-304`):

1. Resolve the version (2.5).
2. Generate the JMX from `requests` when there is no `script`.
3. Write the properties files (`memory-xmx` → `JVM_ARGS -Xmx`).
4. Check JMeter and Java; install JMeter only if it is missing.
5. Build the modified JMX.
6. Run `PluginsManagerCMD install-for-jmx <modified.jmx>` if `detect-plugins`.
7. Attach the results reader.

What Taurus changes in **every** JMX, script mode included (M `jmeter.py:570-604`):

1. `disable-listeners` (default true unless `gui`): disables each
   `ResultCollector` with an empty `filename`. Listeners that write a file stay
   enabled.
2. Scenario `variables` → an `Arguments` element ("Variables from Taurus") at
   test-plan level.
3. Scenario `headers` → a test-plan-level `HeaderManager`.
4. `TestPlan.functional_mode` is set to the engine mode.
5. Adds the KPI writer and the XML writer.
6. Script mode: `force-parent-sample: true` sets every
   `TransactionController.parent=true`. On JMeter 3.2 and later, a
   `CookieManager` with no implementation gets `HC4CookieHandler`.
7. Fills an empty `CSVDataSet` delimiter with `,`.
8. Applies `modifications`.
9. Applies the load settings to thread groups (2.3).

Properties file, in merge order (M `jmeter.py:321-349`):

1. Base config: `jmeter.save.saveservice.autoflush=true`,
   `jmeter.save.saveservice.connect_time=true`,
   `jmeterengine.force.system.exit=true`, `summariser.name=` (empty).
2. `modules.jmeter.properties`, then `scenario.properties`.
3. Forced: `jmeterengine.nongui.port` = `jmeterengine.nongui.maxport` = the
   shutdown UDP port (4445 or the next free one),
   `jmeter.save.saveservice.timestamp_format=ms`,
   `sampleresult.default.encoding=UTF-8`.
4. `user.classpath` = the artifacts dir, the JMX dir, each directory in
   `execution.files`, the parent of each `.jar` in `execution.files`, and the
   user's own `user.classpath`.

Properties whose name starts with `jpgc.` also go to `JVM_ARGS` as `-D`.

Shutdown (M `jmeter.py:396-428`): UDP `Shutdown` to localhost:<port>, wait
`shutdown-wait` × `check-interval` (a cycle count, default 5), then
`StopTestNow`, then kill. A non-zero exit raises `ToolError` with the
`jmeter.log` lines from the first `ERROR`.

### 2.2 Versions, Java and plugins in the image

| Item | Value | Mark |
|---|---|---|
| JMeter 5.5 ("stable", default) | `/shared/.bzt/jmeter-taurus/5.5/` | M `jmeter.py:1518` |
| JMeter 5.6.3 ("latest") | `/shared/.bzt/jmeter-taurus/5.6.3/` | M `jmeter.py:1519` |
| Default `java` | `/usr/bin/java` → Java 8 (`java-8-openjdk-amd64/jre`) | M |
| Other JDKs | 11, 17, 21, 25 | M |
| `bin/user.properties` | stock, all comments | M |
| `cmdrunner` | `lib/cmdrunner-2.3.jar` | M |

**Java.** Taurus checks `java -version` on PATH and installs nothing.
`bin/jmeter` uses `$JAVA_HOME`, else `dirname(dirname(which java))`, so Java 8.
To change it:

- `modules.version-switch.switch-java: <N>` (BlazeMeter service; N = 8, 11,
  17, 21, 25) runs `update-java-alternatives --set java-1.<N>.0-openjdk-amd64`
  in prepare (M `bztcloud/__init__.py:597-611`). The image patches that
  script's root check to `[ "0" -ne 0 ]` and makes `/etc/alternatives` mode
  777, so it works as UID 1337 (M).
- Or `settings.env.JAVA_HOME: /usr/lib/jvm/java-17-openjdk-amd64` (I, from
  `bin/jmeter`).

**`lib/ext` (identical for 5.5 and 5.6.3, M):** the stock
`ApacheJMeter_{bolt,components,core,ftp,functions,http,java,jdbc,jms,junit,ldap,mail,mongodb,native,tcp}.jar`,
and the plugins `jmeter-plugins-casutg-3.1.1`, `-dummy-0.4`, `-ffw-2.0`,
`-fifo-0.2`, `-functions-2.2`, `-json-2.7`, `-manager-1.11`, `-perfmon-2.1`,
`-prmctl-0.4`, `-tst-2.6`.

| Jar | Classes |
|---|---|
| casutg | `ConcurrencyThreadGroup`, `ArrivalsThreadGroup`, `FreeFormArrivalsThreadGroup`, `SteppingThreadGroup`, `UltimateThreadGroup` |
| tst | `VariableThroughputTimer` |
| prmctl | `SetVariablesAction` |
| json | atlantbh `JSONPathAssertion`, `JSONPathExtractor` |
| dummy | `DummySampler` |
| ffw | `FlexibleFileWriter` |

Notable `lib/` jars (M):

| Library | 5.5 | 5.6.3 |
|---|---|---|
| groovy | 3.0.11 | 3.0.20 |
| log4j | 2.17.2 | 2.22.1 |
| jackson | 2.13.3 | 2.16.1 |
| httpclient | 4.5.13 | 4.5.14 (+ httpclient5 5.3) |
| json-path | 2.7.0 | 2.8.0 |
| Saxon-HE | 11.3 | 11.6 |

Both carry `jsoup-1.21.1`, `snakeyaml-2.0`, `commons-text-1.14.0`,
`commons-lang3-3.18.0` (the `fix-jars` replacements), `bsh-2.0b6`,
`rhino-1.7.14`.

**Plugins not in the image:** `jpgc-webdriver`, `jpgc-wsc` (WebSocket),
`bzm-siebel`, `bzm-hls`, `bzm-http2`, `bzm-rte`, `bzm-jmeter-citrix-plugin`, the
gRPC sampler, the MQTT sampler, `RandomCSVDataSetConfig` (`random-order:
true`), the parallel controller (M absence).

**When Taurus installs plugins** (M `jmeter.py:820-831,1566-1584,1610-1629,1748-1769`):

- The `plugins` list is installed **only when Taurus installs JMeter**, that is,
  when the version directory is missing. With a preinstalled JMeter, `plugins`
  does nothing.
- At every run (default `detect-plugins: true`), `PluginsManagerCMD
  install-for-jmx` downloads what the JMX needs from the plugin repository
  (`jpgc.repo.address`; BlazeMeter sets
  `https://jmeter-plugins-fallback.blazemeter.com/jmeter-plugins.json;https://jmeter-plugins.org/repo/`, L).
- Offline that call fails with a warning, and JMeter then fails to load the plan
  (I). `cloud-utils` reports "JMeterExecutor can't start test, check if all
  required plugins are available" (M `bztcloud/__init__.py:184-190`).
- A JMeter version not in the image downloads from the Apache mirrors,
  archive.apache.org and packages.blazemeter.com, plus the plugins manager,
  cmdrunner and fix jars (`jmeter.py:1820-1845`).

### 2.3 `execution` keys and thread groups

| Key | Effect | Mark |
|---|---|---|
| `concurrency` | Total threads, split across enabled thread groups in proportion to their current counts (each gets at least 1). A string such as `${__P(users,10)}` is written as-is to every group. Omitted: each group keeps its count. 0 disables a group | M `jmx/tools.py:166-188,127-128` |
| `ramp-up`, `hold-for` | Applied to every converted group | M `tools.py:150-155` |
| `iterations` | Forces a plain ThreadGroup with `loops=N`. With a duration too, the first limit stops it | M `jmeter.py:186-190`, `jmx/base.py:600-622` |
| `throughput` | Adds a `VariableThroughputTimer` ("Throughput_Limiter") at test-plan level: ramps to `throughput` over ramp-up (in stairs with `steps`), holds for `hold-for`. Needs ramp-up or hold-for | M `tools.py:190-224` |
| `steps` | `ConcurrencyThreadGroup.Steps`; ignored with a plain ThreadGroup | M |
| `distributed: [host,…]` | Adds `-R hosts` and `-G` | M |
| `files` | Directories and jar parents go into `user.classpath` | M |
| `write-xml-jtl` | `error` (default, failures only, `error.jtl`), `full` (all samples, `trace.jtl`), other = none | M `jmeter.py:551-562` |

**Thread-group conversion** (M `tools.py:79-164`, `jmx/threadgroups.py:189-255`):

- Done when `iterations`, `concurrency` or a duration is set. On BlazeMeter
  `concurrency` is always set, so it is always done (I).
- Affects enabled `ThreadGroup`, `SteppingThreadGroup`, `UltimateThreadGroup`,
  `ConcurrencyThreadGroup`, `ArrivalsThreadGroup`, `OpenModelThreadGroup`.
  setUp and tearDown groups are untouched.
- Each is **replaced** by a new `ThreadGroup` or `ConcurrencyThreadGroup` that
  keeps the testname, on-error action and same-user-on-next-iteration.
  Stepping, Ultimate, Arrivals and OpenModel schedules are lost.
- `force-ctg` (default true) chooses `ConcurrencyThreadGroup` when there is a
  duration, no `iterations`, and casutg is in `lib/ext` (it is). Otherwise a
  plain `ThreadGroup`.

### 2.4 `scenario` keys

**Script mode** (`script: file.jmx`, M `jmeter.py:579-599,778-818`):

| Key | Default | Effect |
|---|---|---|
| `script` | — | the JMX path |
| `variables`, `headers` | — | test-plan UDV and HeaderManager |
| `properties` | — | into `jmeter-bzt.properties` |
| `disable-listeners` | true | |
| `force-parent-sample` | false | |
| `modifications.disable` / `.enable` | — | list of testnames, `fnmatch` wildcards |
| `modifications.set-prop` | — | `{"<testname>>prop>subprop": value}`; needs at least 2 parts |

**Requests mode** (`requests:` → `requests.jmx` with one ThreadGroup, M
`tools.py:627-645`). Scenario keys:

| Key | Default | Becomes |
|---|---|---|
| `protocol` | `http` | protocol handler for every request |
| `store-cache` | true | `CacheManager` |
| `store-cookie` | true | `CookieManager`; `cookies: [{name, value, domain (required), path, secure}]` |
| `use-dns-cache-mgr` | true | `DNSCacheManager` and `sun.net.inetaddr.ttl=0` |
| `default-address` | — | HTTP Request Defaults |
| `timeout` | `30s` | Defaults connect and response timeout |
| `retrieve-resources` | **true** | embedded resources are fetched |
| `retrieve-resources-regex`, `concurrent-pool-size` (4), `content-encoding` | | |
| `keepalive`, `follow-redirects`, `random-source-ip`, `think-time`, `force-parent-sample` | true, true, false, —, false | fallback for every request |
| `data-sources` | — | `CSVDataSet` |
| `keystore-config` | — | `KeystoreConfig`; `variable-name`, `start-index`, `end-index`, `preload` all required |
| `authorization` | — | `AuthManager`: items with `url` or `domain`, `name`, `password`, optional `realm`, `mechanism` (only `kerberos` is written) |
| `jsr223` | — | thread-group-level JSR223 elements |

**HTTP request keys** (M `requests_model.py:78-166`, `jmx/http.py:44-71`):

| Key | Default | Notes |
|---|---|---|
| `url` | required | absolute, or a path under `default-address` |
| `label` | url | |
| `method` | `GET` | |
| `headers` | — | request-level HeaderManager |
| `body` | — | string = raw; dict = form arguments, or JSON when Content-Type is `application/json` or the dict is not flat |
| `body-file` | — | used only without `body`/`upload-files` and with a method other than GET |
| `upload-files` | — | `[{param, path, mime-type}]` |
| `timeout`, `keepalive`, `follow-redirects`, `random-source-ip`, `content-encoding` | | |
| `think-time` | — | `500ms` → ConstantTimer; `uniform(mean, dev)`, `gaussian(mean, dev)`, `poisson(mean, dev)` → random timers |

**Extractors** (`{var: shorthand}` or `{var: {…}}`, M `tools.py:297-379`):

| Key | Shorthand | Options (defaults) |
|---|---|---|
| `extract-regexp` | regexp | `subject` body/headers/http-code/url, `template` 1, `match-no` 1, `default` NOT_FOUND, `scope`, `from-variable` |
| `extract-jsonpath` | jsonpath | `default`, `match-no` "0", `concat` false, `scope`, `from-variable` |
| `extract-css-jquery` | expression | `attribute` "", `match-no` 0, `default` |
| `extract-xpath` | xpath | `default`, `validate-xml` false, `ignore-whitespace` true, `match-no` "-1", `use-namespaces`, `use-tolerant-parser` |
| `extract-boundary` | — | `left`, `right` (required), `subject` (body, body-unescaped, body-as-document, response-headers, request-headers, url, code, message), `match-no` 1, `default` |

**Assertions** (M `tools.py:381-420`):

- `assert`: strings, or `{contains: [...], subject: body|headers|http-code,
  regexp: true, not: false, assume-success: false}`.
- `assert-jsonpath`: `{jsonpath, expected-value '', validate false, expect-null
  false, invert false, regexp true}`.
- `assert-xpath`: `{xpath, validate-xml false, ignore-whitespace true,
  use-tolerant-parser false, invert false}`.

**`jsr223`**: a dict, list or string; `language` groovy, `script-file` or
`script-text`, `parameters`, `execute` after|before, `compile-cache` true.

**Logic blocks** (M `tools.py:495-616`): `if`/`then`/`else`, `once`, `loop`
(N or `forever`), `while`, `foreach: "item in collection"`, `transaction`
(`force-parent-sample`, `include-timers`), `include-scenario`, `action`,
`set-variables` (jpgc-prmctl, present). **`setup` and `teardown` crash the
build** ("Visitor for class setupblock not found").

**`data-sources`** (M `dicts.py:100-116`, `jmx/base.py:1242-1286`): a path or
`{path, delimiter (auto; tab), quoted false, loop (true; false in functional),
variable-names ("" = first line is the header), random-order}`. `loop: false`
stops the thread at end of file. `random-order: true` needs a plugin that is
not in the image.

**MQTT** (`protocol: mqtt`, M `jmx/mqtt.py:22-117`): each request has `cmd`:
`connect` (`addr`; port 1883 fixed), `publish` (`topic`, `message`),
`subscribe` (`topic`, `time` 1s, `min-count`), `disconnect`. Plugin downloads
at run time.

**gRPC** (`protocol: grpc`, M `jmx/grpc.py:11-46`): `url:
http|https://host:port/package.Service/Method`, `grpc-proto-folder` (required),
`grpc-lib-folder`, `grpc-max-inbound-message-size` 4194304,
`grpc-max-inbound-metadata-size` 8192, `tls-disable-verification` false,
`timeout` 5s, `metadata`, `body`, `body-file`. Plugin downloads at run time.

**RTE** (mainframe): `bzt.jmx.rte.RTEProtocolHandler` exists but is not
registered. Register it with `modules.jmeter.protocol-handlers.rte:
bzt.jmx.rte.RTEProtocolHandler`, then `protocol: rte`. Its sampler class name
is written truncated (`rte.py:45`), so loading may fail (I). Plugin downloads.

### 2.5 `modules.jmeter` settings

| Key | Default | Notes |
|---|---|---|
| `version` | `5.5` (`5.6.3` with `version-type: latest`) | `auto` reads the version from the JMX |
| `version-type` | `stable` | undocumented |
| `path` | `~/.bzt/jmeter-taurus/{version}/` | |
| `download-link`, `plugins`, `plugins-manager`, `command-runner`, `fix-jars` | | install time only |
| `detect-plugins` | true | `install-for-jmx` at every run (network) |
| `properties`, `system-properties` | | `-q` and `-S` files |
| `memory-xmx` | — | appends `-Xmx<v>` to `JVM_ARGS` |
| `gui` | false | |
| `force-ctg` | true | 2.3 |
| `csv-jtl-flags`, `xml-jtl-flags` | | merged over the writer flags; prefix `^` deletes a flag |
| `error-message-separator`, `shutdown-port` (4445), `shutdown-wait` (5), `cmdline`, `default-protocol` (http), `protocol-handlers` | | |

With `TAURUS_JMETER_DISABLE_AUTO_DETECT=True` (BlazeMeter sets it), only `5.5`
and `5.6.3` are accepted; any other value, `auto` included, is **silently
replaced** by the default (M `jmeter.py:239-247`). The keys `error-file` and
`auto-detect` do not exist.

### 2.6 Results

- **`kpi.jtl`** (CSV with header): time, timestamp, latency, connectTime,
  success, label, code, message, threadName, bytes, hostname, threadCounts.
  Subresults, url and responseData are off (M `jmx/base.py:209-249`). Read by
  `JTLReader`: label = `lb`; concurrency = `allThreads`; an `rc` ending in
  `Exception` is cut to the class name. Transaction controllers are their own
  labels.
- **`error.jtl`** (XML, failed samples only, with assertions, sub-results,
  headers, URL, response data). `JTLErrorsReader` classifies each error as an
  assertion failure, an error (non-2xx/3xx) or a sub-sample error.
- **Functional mode** writes `trace.jtl`; each sample is `PASSED`, `FAILED`
  (assertion) or `BROKEN`.

### 2.7 JMeter under BlazeMeter

- BlazeMeter generates `execution`. The functional overrider forces
  `concurrency: 1`, `iterations: 1`, which always gives a plain ThreadGroup.
- **Version** comes from the UI as `modules.jmeter.version` (`'5.5'`,
  `version-type: stable`) (L). Your YAML value wins if it is 5.5 or 5.6.3.
- **Heap** comes from `settings.env.JVM_ARGS: -Xms3328m -Xmx6656m
  -XX:NewSize=64m -XX:MaxNewSize=128m -XX:MaxTenuringThreshold=2 …` at 8Gi (L).
  A user `memory-xmx` appends a second `-Xmx`, which wins (I).
- **BeanShell server.** `cloud-utils` appends `beanshell.server.port=9000` and
  an empty `beanshell.server.file` to each JMeter's properties; ports 9000 and
  9001 listen on all interfaces (L; TAURUS_CLOUD_INTERNALS row 6).
- **`dynjmx`** rewrites the modified JMX at startup: each enabled
  ConcurrencyThreadGroup with numeric values gets `TargetLevel` →
  `${__P(BM_CTG_TargetLevel,N)}`, `RampUp` → `${__P(BM_CTG_RampUp,N)}`, `Steps`
  → `${__P(BM_CTG_Steps,N)}`; a simple `VariableThroughputTimer` profile gets
  `${__P(blazemeter.throughput,N)}`. Plain ThreadGroups are skipped, so a test
  with `iterations` cannot change load during the run (M
  `bztcloud/helpers/dynjmx.py`).
- **`jmx-rampup`** (enabled when concurrency control is on): it receives
  `concurrency_change` from `cloud-utils` on `localhost:6000`, reads the current
  users from the last `kpi.jtl` line, and sends
  `setProperty("BM_CTG_TargetLevel","N")` over BeanShell telnet (M
  `bzt/modules/services.py:566-633`, `bzt/modules/pyscripts/jmxrampup.py`).
- **CSV split** (`split-files`): each engine keeps line `idx` where `idx %
  num_engines == engine_index` (from 1). A header line goes to one engine
  only: use header-less CSVs and `variable-names` (M; I for the header effect).
- **Run-time downloads to avoid on closed networks:** any plugin missing from
  `lib/ext` (gRPC, MQTT, RTE, WebSocket, HTTP2, HLS, Citrix, Siebel, WebDriver,
  random CSV).

### 2.8 Examples

Existing JMX:

```yaml
execution:
- executor: jmeter
  concurrency: 50
  ramp-up: 2m
  hold-for: 10m
  scenario: existing
scenarios:
  existing:
    script: my-test.jmx
    variables:
      host: api.example.com
    properties:
      my.flag: "true"           # ${__P(my.flag)} in the JMX
    modifications:
      disable: ["Debug*"]
      set-prop:
        "HTTP Request>HTTPSampler.connect_timeout": "5000"
modules:
  jmeter:
    version: 5.6.3
    properties:
      httpclient4.retrycount: 1
    system-properties:
      sun.net.inetaddr.ttl: 0
```

Requests with a data source, extraction and assertions:

```yaml
execution:
- concurrency: 10
  ramp-up: 1m
  hold-for: 5m
  scenario: api
scenarios:
  api:
    default-address: https://api.example.com
    headers:
      Content-Type: application/json
    timeout: 10s
    think-time: uniform(1s, 500ms)
    retrieve-resources: false
    data-sources:
    - path: users.csv
      variable-names: user,pass
    requests:
    - url: /login
      method: POST
      label: login
      body:
        username: ${user}
        password: ${pass}
      extract-jsonpath:
        token: $.token
      assert:
      - contains: ['200']
        subject: http-code
        regexp: false
    - transaction: orders
      do:
      - url: /orders
        headers:
          Authorization: Bearer ${token}
        assert-jsonpath:
        - $.items
        extract-regexp:
          order_id:
            regexp: '"id":"(\w+)"'
            default: NONE
```

gRPC (the plugin downloads at run time):

```yaml
scenarios:
  grpc:
    protocol: grpc
    grpc-proto-folder: protos
    requests:
    - url: https://grpc.example.com:443/helloworld.Greeter/SayHello
      body: {name: taurus}
      metadata: {auth: token123}
      timeout: 3s
```

### 2.9 Gotchas

- Every enabled main thread group is replaced when a load is set.
- Listeners with a `filename` stay enabled and write files.
- Scenario `headers` and `variables` are injected into existing JMX scripts.
- `retrieve-resources` is on by default in requests mode.
- MQTT `connect` cannot set the port from YAML.
- `bzt -cloud` has no resource visitor for MQTT, gRPC or RTE requests, so cloud
  provisioning of such a YAML fails (I from `requests_model.py:433-508`).

### 2.10 Docs versus code (JMeter)

| Topic | Docs | Code |
|---|---|---|
| Default version | 5.4.2 | **5.5**; `version-type: latest` → 5.6.3 |
| `plugins-manager.version`, `command-runner.version` | 1.3, 2.2 | 1.11, 2.3 |
| `plugins` | installs plugins | only when Taurus installs JMeter |
| gRPC | add `jmeter-grpc-request` to `plugins` | no effect on a preinstalled JMeter; `detect-plugins` fetches it |
| Authorization `mechanism` | default digest | only `kerberos` is written |
| Extractor `match-no` | 0 (random) | regexp 1, boundary 1, jsonpath "0", css 0, xpath "-1" |
| `setup`/`teardown` | — | parsed, but crash the JMeter build |
| `TAURUS_JMETER_DISABLE_AUTO_DETECT`, `version-type`, RTE, `shutdown-port`, `cmdline` | absent | present |

## Part 3: Python executors (selenium, apiritif, pytest, robot, locust, molotov)

### 3.1 Python runtime, packages and sys.path

- The executors run `sys.executable`, the system Python 3.12.3. Taurus's
  package directory is `python-packages/3.12.3` (M `engine/engine.py:98-114`).
  `modules.<x>.interpreter` overrides the interpreter for apiritif, pytest and
  robot.
- PYTHONPATH at run time: the image's `/usr/local/taurus-cloud/python:` (empty,
  and the trailing empty entry adds the cwd `/tmp/artifacts`), then
  `/tmp/artifacts/python-packages/3.12.3`, then
  `/shared/.bzt/python-packages/3.12.3`. These come before `dist-packages`, so
  for a package in both places the `/shared/.bzt` copy wins (I, CPython path
  order).
- apiritif, locust and molotov also add the parent of `bzt` to PYTHONPATH, so
  generated scripts import `bzt.resources.*`. Locust adds the artifacts
  directory.

| Package | `/shared/.bzt/python-packages/3.12.3` (wins) | system `dist-packages` |
|---|---|---|
| selenium | 4.49.0 | — |
| apiritif | 1.1.3 (nose2 0.16.0) | — |
| pytest / pytest-xdist | 9.1.1 / 3.8.0 | — |
| locust | 2.46.6 (gevent 26.9.0, geventhttpclient 2.3.9, pyzmq 27.2.0) | — |
| robotframework | 7.5 | 7.5 |
| robotframework-seleniumlibrary | 6.9.0 | — |
| molotov | — | 2.6 (aiohttp 3.14.3), `/usr/local/bin/molotov` |
| requests / urllib3 | 2.34.2 / 2.8.0 | 2.34.2 / 2.7.0 |
| PyVirtualDisplay / EasyProcess | — | 3.0 / 1.1 |
| lxml, jsonpath_ng | 6.1.3, 1.8.0 | lxml 6.1.3 |

Other system packages useful in scripts: boto3 1.35.0, numpy, scipy 1.11.4,
matplotlib, pyyaml, websocket-client 1.9.2, python-socketio, mitmproxy 12.2.3,
cryptography 50.0.1, pycryptodome 3.21.0, psutil 7.2.2. M (dist-info names)

### 3.2 Browsers and drivers (Selenium)

| Item | Path | Version |
|---|---|---|
| Google Chrome | `/opt/google/chrome/chrome`, `/usr/bin/google-chrome-stable` | 154.0.8037.57 |
| chromedriver | `/shared/.bzt/selenium-taurus/tools/drivers/chromedriver/154.0.8037.57/` | 154.0.8037.57 |
| Firefox | `/usr/lib/firefox/firefox`, `/usr/bin/firefox` | 156.0 |
| geckodriver | `/shared/.bzt/selenium-taurus/tools/drivers/geckodriver/0.37.1/` | 0.37.1 |
| Xvfb, xauth | `/usr/bin/` | xvfb 21.1.12 |
| Edge, IE, Opera, Safari | absent | — |

- Taurus takes the highest version directory under
  `~/.bzt/selenium-taurus/tools/drivers/<name>/` (M `_selenium.py:258-279`).
  When `/usr/local/taurus-cloud` exists (BlazeMeter), it ignores
  `modules.selenium.chromedriver.version` and `geckodriver.version`. It
  downloads a driver only when none is installed.
- `executor: selenium` puts both driver directories on PATH (M
  `_selenium.py:101-102`). `executor: apiritif` with `test-mode: selenium` does
  not, and Selenium 4.49 then runs Selenium Manager, which downloads a driver
  and fails on a closed network (I). **Use `executor: selenium`.**
- BlazeMeter starts Xvfb on every run (1024×768). `DISPLAY` is set.

### 3.3 Run-time installs (pip-install, PythonTool)

- `services: [{module: pip-install, packages: [a, b==1.0, {name: c, version:
  2.0}], temp: true}]`. `temp: true` installs into
  `/tmp/artifacts/python-packages/3.12.3` and deletes it after the run;
  `temp: false` uses `/shared/.bzt/python-packages/3.12.3`. A pip failure is
  only logged (M `services.py:90-188`). Needs PyPI.
- Each Python executor checks its packages with `pip list`. Setting
  `modules.<x>.version` pins the first package and installs it (network).
- **Gotcha (M):** apiritif, pytest and robot list the package `"chardet<7"`,
  which never matches a `pip list` name, so each run tries `pip install
  chardet<7` and only logs the failure offline (`services.py:82-88`).
- **Gotcha (M):** `modules.selenium` settings pass to the runner, so
  `modules.selenium.version: X` pins apiritif==X and selenium==X and forces a
  pip install. Do not set it.

### 3.4 `selenium` (wrapper)

The executor checks the selenium package and drivers, puts the drivers on PATH,
and hands the work to a **runner** (M `_selenium.py:39-229`). `modules.selenium`
settings merge under `modules.<runner>`.

Runner selection (M `:108-169`):

- `execution.runner`: one of `apiritif`, `junit`, `testng`, `mocha`, `nunit`,
  `xunit`, `pytest`, `robot`.
- Without `runner`, the script extension: `.java`/`.jar` → junit (testng when
  `testng-xml` is set or `testng.xml` sits beside the script), `.py` →
  apiritif, `.js` → mocha, `.dll`/`.exe` → nunit, `.ts` → playwright, `.rb` →
  rspec (no such module: fails).
- No script and `requests` → apiritif in `test-mode: selenium`.

`modules.selenium` keys: `chromedriver: {version, path, download-link}`,
`geckodriver: {…}`, plus every apiritif key.

`RemoteSeleniumExecutor` (runs the script through a "Taurus Bridge" host) has no
module alias; register it yourself to use it.

### 3.5 `apiritif` (and the Selenium runner)

Command (M `_apiritif/executor.py:181-208`):

```
python -m apiritif.loadgen --result-file-template /tmp/artifacts/apiritif.%s.csv \
  [--concurrency N] [--iterations N] [--hold-for S] [--ramp-up S] [--steps N] [--verbose] <script.py>
```

- With `requests`, Taurus generates `test_requests.py` (and `webdriver.log` in
  Selenium mode).
- All users run as threads in **one process**; each iteration runs the tests
  through nose2. A user stops at the iteration limit or at ramp-up + hold-for,
  whichever comes first.
- Execution keys: `concurrency`, `ramp-up`, `hold-for`, `iterations`, `steps`.
  `throughput` is ignored. Default iterations: 0 (unlimited) when a duration
  exists, otherwise 1. `execution.test-mode`: `apiritif` (default) or
  `selenium`.

`modules.apiritif` keys (M):

| Key | Default | Effect |
|---|---|---|
| `interpreter` | `sys.executable` | |
| `verbose` | `settings.verbose` | `--verbose`; HTTP debug logging |
| `plugins-path` | none | env `PLUGINS_PATH`; apiritif imports each module in it |
| `ignore-unknown-actions` | false | warn instead of fail |
| `generate-flow-markers` | none (true with `remote`) | `/* FLOW_MARKER … */` through `execute_script` |
| `capabilities`, `remote` | — | settings, then scenario, then execution; dicts merge |
| `options.ignore-proxy` | — | `ignore_local_proxy_environment_variables()` |
| `options.arguments` | — | browser arguments, for example `--headless=new`, `--window-size=1920,1080` |
| `options.experimental-options` | — | Chrome only |
| `options.preferences` | — | Firefox only |

Results: load mode reads `apiritif.<n>.csv` (JTL); functional mode reads LDJSON.
Labels are the request `label` (default the URL), the `transaction` name or the
include-scenario name.

#### 3.5.1 HTTP requests mode (`test-mode: apiritif`)

Scenario keys (M `_apiritif/generator.py:2085-2182`): `default-address`,
`keepalive` (true), `store-cookie` (true), `follow-redirects` (true),
`auto-assert-ok` (true), `base-path`, `timeout`, `headers`, `variables`
(`self.vars`), `data-sources` (`{path, variable-names, delimiter, quoted,
encoding, loop}`), `certificate`, `passphrase`.

Request keys:

- `url`, `label`, `method`, `headers`, `body`, `timeout`, `follow-redirects`,
  `think-time`.
- A dict or list body with `Content-Type: application/json` is sent as JSON; a
  dict on GET becomes query `params`; another dict is form data.
- **`body-file` and `upload-files` are ignored.**
- Assertions: `assert` (`contains`, `subject` body|headers|http-code, `regexp`,
  `not`), `assert-jsonpath` (`jsonpath`, `expected-value`, `invert`),
  `assert-xpath` (`xpath`, `use-tolerant-parser`, `validate-xml`, `invert`).
- Extractors: `extract-jsonpath: {var: {jsonpath, default}}`, `extract-regexp:
  {var: {regexp, default}}` (no `template`, no `match-no`), `extract-xpath`.
  No CSS or boundary extractor.

Blocks: `transaction` + `do`, `include-scenario`, `set-variables`, `setup`,
`teardown`. **Not supported:** `if`, `loop`, `while`, `foreach`, `once`,
`action`.

`${…}` expressions (M `_apiritif/jmeter_functions.py:207-294`): `${var}`,
`${a.b}`, and exactly these functions: `__time(format,var)`,
`__Random(min,max,var)`, `__RandomString(size,chars,var)`,
`__base64Encode(t)`, `__base64Decode(t)`, `__urlencode(t)`, `__UUID()`. Any
other function, `${__P(x)}` included, fails at run time (I).

#### 3.5.2 Selenium requests mode

Scenario keys:

| Key | Default | Note |
|---|---|---|
| `browser` | **firefox** | `chrome`, `firefox`, `edge`, `ie`, `opera`, `chrome-android`, `safari-ios`; `remote` only with a `remote` address. Only Chrome and Firefox exist in the image |
| `timeout` | 30s | implicit wait and page-load wait |
| `headless` | false | **No effect** with Selenium 4: the generator writes `options.headless = True`. Use `options.arguments: [--headless=new]` |
| `remote`, `capabilities` | — | keys starting `blazemeter` go into `bzm:options` |
| `default-address`, `variables`, `data-sources`, `generate-flow-markers` | | |

There is no `windowSize` key: use `resizeWindow(w,h)`, `maximizeWindow()` or
`--window-size`. Taurus always adds `--no-sandbox`, `--disable-dev-shm-usage`
and `--disable-gpu` for Chrome.

Request keys: `url` (opens `default-address + url`), `timeout`, `actions`,
`assert` (on page source), `think-time`, `report-inside-actions: true` (each
action becomes a sub-transaction). Do not use extractors in Selenium mode.

**Action syntax.** String form: `actionByLocator(selector): value`, case
insensitive. Dict form: `{type: <action>, locators: [{css: ..}, {xpath: ..}],
param: .., value: ..}`; **both `param` and `value` must be present** (null is
allowed). Locator keys: `xpath`, `css`, `name`, `id`, `linktext`; the first
that matches wins. Locator tags in the string form: `byXPath`, `byCSS`,
`byID`, `byName`, `byLinkText`, `byElement` (a foreach variable), `byShadow`
(comma-separated CSS path through shadow roots).

| Action | Behaviour |
|---|---|
| `go(url)` | open; then wait for `document.readyState == complete` |
| `clickByX`, `doubleClickByX`, `contextClickByX`, `mouseDownByX`, `mouseUpByX`, `mouseOverByX`, `mouseOutByX` | click or ActionChains |
| `dragByX(src): elementByX(dst)` | drag and drop |
| `typeByX(sel): text`, `typeSecretByX(sel): text` | clear, then type (secret is hidden in logs) |
| `keysByX(sel): KEY_ENTER` | `Keys.*` |
| `submitByX`, `selectByX(sel): visible text` | |
| `waitForByX(sel, cond): 10s` | **two arguments**; cond = present, visible, clickable, notpresent, notvisible, notclickable |
| `pauseFor(2s)` | sleep |
| `assertTextByX(sel): t`, `assertValueByX(sel): v`, `assertTitle(t)`, `assertEval(js)` | |
| `storeTextByX(sel): var`, `storeValueByX(sel): var`, `storeTitle(): var`, `storeString(v): var`, `storeEval(js): var` | |
| `editContentByX(sel): html` | needs `contenteditable` |
| `echoString(t)`, `scriptEval(js)`, `rawCode: <python>` | |
| `screenshot([file])` | default `$TAURUS_ARTIFACTS_DIR/screenshot-<ms>.png` |
| `clearCookies()`, `openWindow(url)`, `switchWindow(idx\|name)`, `closeWindow([name])`, `resizeWindow(w,h)`, `maximizeWindow()` | |
| `switchFrame(index=N)`, `switchFrame(relative=parent)`, `switchFrameByIdx(N)`, `switchFrameByName/ByID/ByCSS/ByXPath(sel)` | **`switchFrame(relative=top)` fails** with Selenium 4 |
| `alert(OK)`, `alert(Dismiss)`, `assertDialog(type): msg`, `answerDialog(type): value` | |
| `if: <js>` + `then`, `else` | |
| `loop: i` + `start`, `end`, `step`, `do` | |
| `foreach: el` + `locators` + `do: [clickByElement(el)]` | |
| `loopOverData: users.csv` + `variable: row`, `from`, `to`, `do` | `${row.col}` |

`wait` raises "Could not build code"; `log` is ignored. Use `waitFor`.

**Script mode.** `script: x.py` runs your `unittest.TestCase` file through
nose2. Create the driver yourself and pass `--no-sandbox` to Chrome (the engine
has no root). `runner: pytest` or `runner: robot` also work.

#### 3.5.3 BlazeMeter add-ons

- `func-execution-overrider`: concurrency 1, iterations 1 for functional tests.
- `func-sender` (`bztcloud/reporters/functional.py`): sends each request or
  transaction sample to BlazeMeter and stores bodies on object storage.
- Apiritif plugins in `/usr/local/taurus-cloud/apiritif_plugins` map flow
  markers and actions to BlazeMeter test cases. No file in the image sets
  `plugins-path`; BlazeMeter's run config must (I).
- BlazeMeter replaces `${__P(name)}` with secret values in the uploaded YAML
  only when an execution uses `executor: selenium` (M
  `pyscripts/utils.py:365,378-394`).

### 3.6 `pytest`

```
python bzt/resources/pytest_runner.py --report-file PyTestExecutor.ldjson [-i iterations] [-d hold] [-n N] <additional-args> <script>
```

- `concurrency` → pytest-xdist workers (`-n N --dist loadscope`), capped at the
  node's CPU count (not the container limit, I).
- `iterations`, `hold-for` honoured; `ramp-up`, `throughput`, `steps` ignored.
- Scenario keys: `script` (file or directory), `additional-args` (string).
- `modules.pytest`: `interpreter`, `verbose`, `version`.
- Results: one sample per test (PASSED, FAILED, BROKEN, SKIPPED). If the test
  uses `apiritif.http`, its requests become the samples.

### 3.7 `robot`

```
python bzt/resources/robot_runner.py --report-file .. [--iterations N] [--duration hold] [--variablefile f] [--include tags] \
  --outputfile output.xml --logfile log.html [--cmdline "..."] <script>
```

- `iterations`, `hold-for` honoured; `concurrency`, `ramp-up` ignored.
- Scenario keys: `script` (`.robot` file or directory), `variables` (dict →
  `robot-vars.yaml`, or a variable-file path), `tags` (comma string →
  `--include`).
- `modules.robot.cmdline`: Taurus removes every `-` and passes key=value pairs
  to `robot.run`, so values with hyphens are corrupted.
- SeleniumLibrary finds drivers only on PATH: use `executor: selenium` with
  `runner: robot` (I).

### 3.8 `locust`

```
python bzt/resources/locustio-taurus-wrapper.py -f <script> --logfile=locust.log --headless --only-summary \
  --users=<concurrency> --spawn-rate=<concurrency/ramp-up> --run-time=<ramp-up+hold, default 10> --stop-timeout=10 [--host=<default-address>]
```

- `concurrency`, `ramp-up`, `hold-for`. **With no duration the run is 10 s.**
- `iterations` → env `LOCUST_NUMREQUESTS = iterations × concurrency`, a request
  limit.
- `throughput`, `steps` ignored.
- `master: true` + `workers: N` runs only the master and divides `concurrency`
  by `workers`. Not useful on one engine.
- Script: an `HttpUser` class. Do not name the file `locust.py`.
  `default-address` overrides the script's `host`.
- Requests mode generates `generated_locust.py`: methods get, delete, head,
  options, put, post (**not PATCH**, a typo in `_locustio.py:349`); a dict body
  is sent as JSON text; `keepalive: false` adds `Connection: close`; request
  `timeout` default 30s; `think-time`; `assert` on body or http-code. No
  extractors, transactions or include-scenario.
- Results: the wrapper writes a JTL CSV.

### 3.9 `molotov`

```
/usr/local/bin/molotov [--workers <concurrency>] [--processes <execution.processes>] [--ramp-up S] --duration <ceil(hold)> [--delay <think-time>] --use-extension=bzt.resources.molotov_ext <script>
```

- `concurrency` → `--workers`; `execution.processes`; `ramp-up`; `hold-for`
  (**required**: with none, `--duration 0` ends at once, I). `iterations`,
  `throughput` ignored.
- Scenario keys: `script`, `think-time`. `modules.molotov`: `path`, `cmdline`.
- Results: `molotov-report.ldjson`; label = the scenario function name.

### 3.10 Examples

Selenium, requests mode:

```yaml
execution:
- executor: selenium
  scenario: sel
  iterations: 1
scenarios:
  sel:
    browser: Chrome
    timeout: 10s
    default-address: https://blazedemo.com
    variables: {city: Paris}
    requests:
    - label: home
      url: /
      actions:
      - waitForByCSS(input[type=submit], visible): 10s
      - selectByName(fromPort): ${city}
      - clickByCSS(input[type=submit])
      - assertTitle(BlazeDemo - reserve)
    - label: purchase
      actions:
      - go(https://blazedemo.com/purchase.php)
      - typeByID(inputName): John
      - type: click
        locators: [{css: input.btn-primary}, {xpath: "//input[@type='submit']"}]
        param: null
        value: null
      - storeTitle(): page_title
      - echoString(${page_title})
modules:
  selenium:
    options:
      arguments: [--headless=new, --window-size=1920,1080]
```

Apiritif HTTP:

```yaml
execution:
- executor: apiritif
  scenario: api
  concurrency: 5
  ramp-up: 30s
  hold-for: 2m
scenarios:
  api:
    default-address: https://blazedemo.com
    timeout: 10s
    headers: {User-Agent: taurus}
    data-sources: [{path: users.csv, delimiter: ','}]
    requests:
    - transaction: book
      do:
      - url: /
        assert: [{contains: [BlazeDemo], regexp: false}]
        extract-regexp: {title: {regexp: "<title>(.+?)</title>", default: NONE}}
      - url: /reserve.php
        method: POST
        body: {fromPort: "${city}", toPort: London}
        assert: [{subject: http-code, contains: [200]}]
```

pytest, Robot, Locust, Molotov:

```yaml
execution:
- executor: pytest
  scenario: pt
  concurrency: 2
  iterations: 10
- executor: robot
  scenario: rb
  iterations: 1
- executor: locust
  scenario: lc
  concurrency: 10
  ramp-up: 30s
  hold-for: 2m
- executor: molotov
  scenario: mt
  concurrency: 4
  ramp-up: 10s
  hold-for: 60s
scenarios:
  pt:
    script: test_api.py
    additional-args: -k smoke --tb=short
  rb:
    script: tests.robot
    variables: {BASE_URL: https://blazedemo.com}
    tags: smoke
  lc:
    default-address: https://blazedemo.com
    script: locustfile.py   # class U(HttpUser): @task def t(self): self.client.get("/")
  mt:
    script: loadtest.py     # @molotov.scenario(weight=100) async def home(session): ...
```

### 3.11 Docs versus code (Python)

1. `switchFrame(relative=top)` calls `driver.switch_to_default_content()`,
   which Selenium 4.49 does not have (M `resources/selenium_extras.py:445`).
2. `headless: true` writes `options.headless = True`, which does nothing in
   Selenium 4 (M `_apiritif/generator.py:1250-1252`).
3. `browser: Remote` works only with a `remote` address.
4. The default browser is Firefox.
5. Locust requests: the docs say GET and POST; the code also takes delete,
   head, options and put, but not PATCH, and sends a dict body as JSON.
6. Locust distributed mode uses `workers`, not `slaves`, and divides the
   concurrency.
7. `body-file` is ignored by the Apiritif generator.
8. Apiritif supports exactly seven JMeter functions; `__P` is not one.
9. `wait` is listed as an action but raises; use `waitFor`.
10. `waitForByCSS(x)` with one argument (docs) raises "Incorrect amount of
    arguments"; give the condition.

## Part 4: Other executors (Gatling, Java, JavaScript, .NET, native tools)

Runtimes in the image (M, dpkg status and listings):

- Node 20.20.2 (`/usr/bin/node`), npm 11.20.0, npx.
- Java: `java` → **Java 8**; `javac` and `jar` → **JDK 25**. JDKs 8u504,
  11.0.32, 17.0.20, 21.0.12, 25.0.4. `JAVA_HOME` is not set. Change the run
  JVM with `modules.version-switch.switch-java: <8|11|17|21|25>` (BlazeMeter
  image; works as UID 1337 because the image patches the root check out of
  `update-java-alternatives`, M) or with `settings.env.JAVA_HOME`.
- .NET SDK 8.0.423, runtime 8.0.29 (`/usr/bin/dotnet`). No Mono.
- Ruby 3.4.11 (no rspec gem). Erlang 25.3.2.8.

### 4.1 `gatling` (`bzt/modules/gatling.py`)

**What it runs (M):**

- With `requests` and no `script`, Taurus generates `TaurusSimulation_<id>.scala`
  from `resources/gatling/v3_script.tpl` and sets `simulation` to it (`:480-513`).
- It copies `bin/gatling.sh` to `gatling-launcher.sh` and changes it: adds
  `${JAVA_CLASSPATH}`, sets `JAVA_OPTS=" -Xms32M -Xmx128M ${JAVA_OPTS}"`, adds
  `-rm local -rd Taurus` (`:1149-1197`).
- It sets `GATLING_HOME`, `NO_PAUSE=TRUE` and `JAVA_OPTS` = `-D<key>=<value>`
  for every property, then `java-opts` (`:585-608`). Properties include
  `gatling.core.outputDirectoryBaseName`, the resources and results
  directories (artifacts), `gatling.core.directory.simulations` (the script's
  directory), `gatling.core.simulationClass`, and the load values
  `concurrency`, `ramp-up`, `hold-for`, `iterations`, `throughput`.
- For 3.8.0 and later it copies the script and `additional-classpath` jars into
  `GATLING_HOME/user-files/lib` and `.scala` into `user-files/simulations`.

**Tool:** Gatling 3.9.5 at `/shared/.bzt/gatling-taurus/3.9.5/`, run on Java 8.
Another `version` downloads from repo1.maven.org; 3.11 and later use the
Maven-plugin mode, which downloads Maven and all dependencies.

**Execution (M `:559-575`):** Taurus passes `concurrency`, `ramp-up`,
`hold-for`, `iterations` and `throughput` (only with a duration) as `-D`
properties. `steps` is ignored. **A user script must read them itself**, for
example `Integer.getInteger("concurrency", 1)`. The generated script uses
`rampUsers(concurrency) during rampUp` (or `atOnceUsers`), `forever` or
`repeat(iterations)`, `throttle(reachRps(throughput) in rampUp,
holdFor(Int.MaxValue))`, and `maxDuration(ramp-up + hold-for)`.

**Scenario keys:**

| Key | Effect |
|---|---|
| `script` | `.scala`, `.java`, `.jar` or a directory |
| `simulation` | fully qualified class. **Required** when more than one simulation exists (otherwise `TaurusConfigError`) |
| `properties` | over `modules.gatling.properties` |
| `additional-classpath` | jars |
| `default-address`, `headers` | |
| `retrieve-resources`, `retrieve-resources-regex` | `inferHtmlResources(...)` |
| `store-cache` | true; false → `.disableCaching` |
| `data-sources` | `path`, `delimiter`, `loop` (true → `.circular`) |
| `timeout` | maps to `gatling.http.ahc.requestTimeout`, which Gatling 3.9 does not read (I) |

Request keys (M `:159-383`): `url`, `method`, `label`, `headers`, `body`
(string → `StringBody`, dict → `formParam`), `think-time` (`.pause`),
`follow-redirects: false`, `assert` (`contains` required; `subject` body or
http-code; `headers` subject is not implemented and drops all the request's
assertions; `regexp`, `not`), extractors `extract-regexp` (`regexp`,
`match-no`, `default`), `extract-jsonpath` (`jsonpath`, `default`; **the code
generates `jmesPath(...)`**, so write JMESPath), `extract-xpath`,
`extract-css-jquery` (`expression`, `default`). `${var}` becomes `#{var}`.
`set-variables` and `include-scenario` work.

**Gotcha (M `:294,304,314,324`):** extractors read `match-no` and `default`
with no fallback. The short form raises KeyError. Always give the full form.

`modules.gatling`: `version` 3.9.5, `path`, `download-link`, `java-opts`
(appended last: put `-Xmx` here), `maven-opts`, `properties`
(`gatling.data.file.bufferSize: 256`), `dir-prefix`, `additional-classpath`.

**Results:** `simulation.log` (tab-separated; binary for 3.11+). Label = request
name. `OK` → 200; `KO` → the code parsed from "…but actually found 404", else
`N/A`. Requests in a group report under the group label.

**Gotchas:** Gatling compiles every `.scala` and `.java` file in the script's
directory (`/tmp/artifacts` on BlazeMeter) (I). The `-Xmx128M` from
`gatling.sh` can come first: set `java-opts` (I).

```yaml
execution:
- executor: gatling
  concurrency: 10
  ramp-up: 30s
  hold-for: 5m
  scenario: sim
scenarios:
  sim:
    script: BasicSimulation.scala
    simulation: tests.gatling.BasicSimulation
modules:
  gatling:
    java-opts: "-Xmx2g"
```

```yaml
scenarios:
  gen:
    default-address: https://blazedemo.com
    requests:
    - url: /
      extract-regexp:
        title: {regexp: '<title>(\w+)</title>', match-no: 1, default: NONE}
      assert:
      - contains: ['200']
        subject: http-code
    - url: /reserve.php
      method: POST
      body: {fromPort: Paris}
      think-time: 1s
```

### 4.2 `junit` and `testng` (`bzt/modules/java/executors.py`, `tools.py`)

**What they run (M):** Taurus compiles every `.java` file of the script with
`javac -source <compile-target-java> -target <compile-target-java> -d
<artifacts>/classes -cp <classpath>` and packs `compiled.jar` (`:121-163`).

- junit: `java -cp <cp> -Djna.nosys=true com.blazemeter.taurus.junit.CustomRunner
  runner.properties`. The properties file holds `properties`, `junit_version`,
  `report_file`, `iterations`, `hold_for`, `concurrency`, `ramp_up`, `steps`,
  `run_items`, `include_category`, `exclude_category`.
- testng: `java -cp <cp> com.blazemeter.taurus.testng.TestNGRunner
  runner.properties` (`report_file`, `iterations`, `hold_for`, `target_N`,
  `testng_config`).

**Jars in `/shared/.bzt/selenium-taurus/` (M):** JUnit 4.13.2, hamcrest-core
1.3, `json.jar`, JUnit Jupiter 5.10.3 (api, engine, vintage), JUnit Platform
1.10.3, apiguardian 1.1.2, opentest4j 1.3.0, TestNG 7.10.2,
taurus-java-helpers 1.27. **No Selenium Java jar.** A Selenium test must add
its own jars with `additional-classpath`.

**Java (M):** the run uses `java` = Java 8, and `javac` is JDK 25 with
`-source 1.8`. Code that calls an API newer than Java 8 compiles and then fails
(I). **TestNG 7.10.2 classes are version 55 (Java 11)**, so the TestNG runner
fails on Java 8 with `UnsupportedClassVersionError`: set `switch-java: 11` or
later.

**Execution:** junit honours `concurrency`, `ramp-up`, `steps`, `iterations`,
`hold-for`, and reads `run-items`, `include-categories`, `exclude-categories`,
`properties` at execution level. testng honours `iterations` and `hold-for`
only. `testng-xml` is read **only at execution level**; else `testng.xml`
beside the script is used unless `autodetect-xml: false`.

**Scenario keys:** `script` (`.java` file, directory, `.jar`, directory of
jars), `additional-classpath`, `properties` (junit), `run-items`,
`include-categories`, `exclude-categories` (junit; list or comma string).

**Settings:** `compile-target-java` (`"1.8"`), `working-dir` (`classes`),
`jar-name` (`compiled.jar`), `additional-classpath`, `hamcrest-core`,
`json-jar`, `properties`, `junit-version` (4; set 5 for Jupiter), `path`.
`modules.testng.path` is ignored (wrong dict key, `:557-562`).

**Results:** `.ldjson` (functional) or `.csv` (junit load). Labels are test
names (I).

```yaml
execution:
- executor: junit
  concurrency: 5
  hold-for: 2m
  scenario: j
scenarios:
  j:
    script: tests/
    additional-classpath: [libs/selenium-java-4.x.jar]
modules:
  junit:
    junit-version: 5
  version-switch:
    switch-java: 17          # BlazeMeter image only
```

### 4.3 `mocha`

- `node <bzt>/resources/mocha-taurus-plugin.js --report-file <ldjson>
  --test-suite <script> [--iterations N] [--hold-for S]`; `NODE_PATH` includes
  the tools directory. It loads each `*.js` of a directory (not
  subdirectories). One iteration when neither limit is set.
- Mocha 11.7.5, selenium-webdriver 4.23.0 in
  `/shared/.bzt/selenium-taurus/mocha/node_modules`; no npm call.
- `iterations`, `hold-for` only. Scenario: `script`. Setting: `tools-dir`.

```yaml
execution:
- executor: mocha
  iterations: 3
  scenario: {script: tests/}
```

### 4.4 `newman`

- `node ~/.bzt/newman/node_modules/newman/bin/newman.js run <collection>
  --reporters taurus --suppress-exit-code --insecure [--timeout-request ms]
  [--delay-request ms] --globals <file> --environment <file>
  [--iteration-count N]`.
- Newman 6.2.2. Only `iterations` is honoured.
- Scenario: `script` (collection JSON), `timeout`, `think-time`, `globals`,
  `environment` (a file path or a list of `{key, value}`). **The dict form
  keeps only the last variable** (M `:441-450`).

```yaml
execution:
- executor: newman
  iterations: 2
  scenario: pm
scenarios:
  pm:
    script: collection.json
    environment: env.json
    globals:
    - {key: host, value: blazedemo.com}
```

### 4.5 `playwright`

- `npx playwright test <script> --reporter "@taurus/playwright-custom-reporter[,…]"
  --output <artifacts>/test-output --workers <concurrency> --repeat-each <R>
  [--project=<browser>] [-g '<test>']`, in the script's directory. `R` =
  concurrency × iterations, or 1000 with a duration and no iterations; the
  reporter stops the run at the duration. `BASE_URL` comes from
  `settings.env`.
- Image: `@playwright/test`, `playwright`, `playwright-core` 1.63.0 and the
  reporter 1.0.1 in `/shared/.bzt/playwright`; browsers in
  `/opt/playwright/browsers` (Chromium 153, Firefox 155, WebKit 26.6).
- **Frozen store (BlazeMeter build):** with
  `PLAYWRIGHT_TEST_PACKAGE_FORCED_VERSION=1.63.0` (set in `/etc/profile.d`),
  Taurus symlinks the packages into `<script dir>/node_modules`, rewrites
  `package.json` to pin `@playwright/test` `^1.63.0` (**your pin is
  replaced**), installs your other dependencies with `npm install --offline`
  then `--prefer-offline` (network), and skips `playwright install`.
- Execution: `concurrency` → `--workers`; `iterations`, `hold-for`.
  `ramp-up`, `throughput`, `steps` ignored.
- Scenario: `script` (`.ts`/`.js` or directory; `playwright.config.ts` must be
  in that directory), `browser` (`--project`, must exist in your config),
  `test` (`-g`), `reporters`, `report-granularity`, `report-exclude-prefix`.
- Results: `taurus-playwright-reporter.jsonl`.

```yaml
execution:
- executor: playwright
  concurrency: 2
  iterations: 5
  scenario: pw
settings:
  env: {BASE_URL: https://blazedemo.com/}
scenarios:
  pw:
    script: example.spec.ts
    browser: chromium
```

`remote-playwright` runs on a Taurus Bridge host (`bridge-url` or `BRIDGE_URL`)
and uploads only the spec and the config. `playwright-wait` is BlazeMeter's
Playwright BBT executor: BlazeMeter selects it, the engine asks BlazeMeter to
start a browser container on a GUI Functional location and waits for its
results (TAURUS_CLOUD_INTERNALS, Executors).

### 4.6 `nunit` and `xunit`

- `dotnet run --project <bzt>/resources/dotnet/DotnetTestRunner -- nUnit|xUnit
  --target <dll> --report-file <ldjson> [--iterations N] [--duration hold]
  [--concurrency N] [--ramp-up S]`.
- `script` is a compiled test DLL. Load keys are honoured. No settings.
- **Likely broken on BlazeMeter engines (I):** the runner project has no
  restored packages and no build output in the image, and its directory is
  owned by root (0755). `dotnet run` must restore from nuget.org and write
  `obj/` there, which fails as UID 1337 and on a closed network. Prove it with
  a live run before you rely on it.

### 4.7 Native load tools

| Executor | Command (M) | Honours | Notes |
|---|---|---|---|
| `k6` 2.3.0 | `k6 run --out csv=kpi.csv [--stage …\|--vus N --duration Ns\|--iterations N] --no-usage-report [cmdline] <script>` | `concurrency`, `ramp-up`, `hold-for`, `iterations` (only without a duration) | Script only. With `ramp-up`, the second stage is `hold-for − ramp-up` (bug): set `hold-for` longer than `ramp-up`. A non-zero exit is not reported |
| `ab` 2.3 | `ab [-t hold \| -n iterations×concurrency] -c N -d -r -g <tsv> -H … [-k] <url>` | `concurrency`, `hold-for` or `iterations` | Requests only; the **first** request, **GET** only. No response codes or errors in results |
| `siege` 4.0.7 | `siege [--reps N \| --time NS] [--delay t \| --benchmark] --concurrent N --file <urls>` | `concurrency`, `iterations` or `hold-for` (one required) | `script` = URL file; `requests` keep only URLs (method and body dropped). No error text |
| `tsung` 1.7.0 | `tsung -f <config.xml> -l <dir> -w 0 start` | **`concurrency` = new users per second**; `hold-for` required | `script` (XML; Taurus replaces `<load>`) or `requests`. Generated configs use plain TCP, so `https` fails (I) |

```yaml
execution:
- executor: k6
  concurrency: 10
  hold-for: 2m
  scenario: {script: test.js}
```

### 4.8 `external-results-loader`

Imports an existing results file and runs no tool. Keys on the execution or the
scenario: `data-file` or `data-file-pattern` (newest match), `errors-file`,
`wait-for-file` (1 s), `results-timeout`. The format is detected from the
header: ab TSV, XML JTL, Gatling `simulation.log`, CSV JTL.

```yaml
execution:
- executor: external-results-loader
  data-file: results.jtl
```

### 4.9 Converters and proxy2jmx

| Tool | Use |
|---|---|
| `jmx2yaml <file.jmx>` (`-o`, `-d`, `-j`) | JMX → Taurus YAML. Converts thread groups (CTG and Stepping included), HTTP samplers, managers, extractors, assertions, CSV DataSet, controllers (If, Loop, While, ForEach, Transaction, Once, Interleave, RunTime), JSR223/BeanShell, timers. Other elements are dropped with a warning |
| `soapui2yaml <file.xml>` (`-t <test-case>`) | SoapUI project → YAML |
| `swagger2yaml <spec>` (`--scenarios-from-paths`, `--parameter-interpolation values\|variables\|none`) | OpenAPI → YAML |
| `proxy2jmx` service | Records through BlazeMeter's recording proxy and builds a JMX. Needs a token and the BlazeMeter API; no use inside an engine |

### 4.10 Docs versus code (other executors)

1. Gatling `simulation` is passed as `-Dgatling.core.simulationClass`, not `-s`.
2. Gatling extractor shorthand raises KeyError; give `default` (and `match-no`).
3. Gatling "JSONPath" is generated as `jmesPath(...)`.
4. Gatling ignores `keepalive`; `timeout` maps to a key Gatling 3.9 does not
   read.
5. Gatling `additional-classpath` works on 3.8+ (docs: "no longer supported").
6. JUnit/TestNG: the docs say Taurus adds `selenium-server`; it does not.
7. `modules.testng.path` is ignored.
8. Mocha is 11.7.5, not v4.
9. Newman `globals` as a dict keeps only the last variable.
10. k6 ignores `iterations` with a duration, and the second stage is wrong.
11. JUnit `compile-target-java` defaults to `1.8` (docs: `1.7`).

## Part 5: Running a Taurus YAML in BlazeMeter

This part is the YAML author's view: what changes between `bzt my.yml` on a
laptop and the same YAML run as a BlazeMeter test on a public or private
location. What runs inside the engine (launcher, Jetpack, uploads, CA, network,
exit codes) is in [TAURUS_CLOUD_INTERNALS.md](TAURUS_CLOUD_INTERNALS.md). This
section refers to it and does not repeat it.

Marks: **M** read in code (`module:line`), **L** seen in the live run of
2026-10-01 (TAURUS_CLOUD_INTERNALS, "Evidence and scope"), **D** documentation
only, **I** inferred. Short names: `CP` bzt/modules/blazemeter/cloud_provisioning.py,
`CT` .../cloud_test.py, `PF` .../project_finder.py, `BASE`
bzt/resources/10-base-config.yml, `EM` bzt/engine/modules.py, `EN`
bzt/engine/engine.py, `EH` bzt/environment_helpers.py, `UT` bzt/utils.py, `BZA`
bzt/bza.py, `SVC` bzt/modules/services.py, `JM` bzt/modules/jmeter.py, `BZ` bztcloud/\_\_init\_\_.py, `CFG`
bztcloud/50-bztcloud.yml, `FO` bztcloud/final-overrides.yml, `FEO`
bztcloud/func_exec_overrider.py, `LIM` bztcustom/limiter.py, `U` pyscripts/utils.py.

### 5.1 Two ways a YAML reaches BlazeMeter

| Path | What the author does | What BlazeMeter receives |
|---|---|---|
| **CLI** (`provisioning: cloud`) | `bzt my.yml -cloud` on a laptop with an API key | Taurus loads and merges the config locally, rewrites it, and uploads it as `taurus.yml` plus the files it detects (BZA:556-578, in chunks of 50). Then it starts the test and follows it. |
| **UI or API** | Create a Taurus test, upload the YAML as the main file and every file it uses | The YAML exactly as uploaded. No local rewrite happens. |

Both paths end the same way on the engine. BlazeMeter generates `execution`
itself, puts it in a "custom config", deletes `execution` from the uploaded
YAML (the "original config"), and runs
`bzt <custom> <original> final-overrides.yml` (U:354-364; L). The merge order
has consequences for the author:

1. Keys in the uploaded YAML **override** BlazeMeter's custom config, because
   the original config loads after it. This includes `settings.env`,
   `modules.jmeter.version` and `modules.jmeter.properties`. M (load order L;
   merge UT:333-366)
2. Lists **append**, so `reporting:` and `services:` items add to
   BlazeMeter's items. The prefixes `~key` (replace) and `^key` (delete) also
   work on BlazeMeter's items (UT:342-354). `~reporting` or `~services` removes
   BlazeMeter's reporters or services, and the run then sends no results or
   never gets its start command. I
3. `final-overrides.yml` loads last and sets `provisioning: local` (FO:2). On
   the engine, `provisioning: cloud` in the YAML has no effect. M

**Parse trap (M, U:344-371).** The launcher reads the original config with
`yaml.safe_load` and writes it again. When that read fails (for example, a file
with several `---` documents, or a custom YAML tag), the launcher logs
"Error handling original config as yaml; saving file as is", but writes
nothing. The original config is then **empty**, and the run uses only
BlazeMeter's `execution` and defaults. Keep the uploaded YAML a single plain
document. I (effect)

### 5.2 Top-level keys under BlazeMeter

| Key | CLI path (`-cloud`) | On the engine (both paths) |
|---|---|---|
| `execution` | Kept; `concurrency`/`throughput` reduced to the cloud value (CP:350-359); locations checked (CT:96-117) | **Replaced.** BlazeMeter's generated list runs. L: `concurrency`, `hold-for`, `ramp-up`, `executor`, `scenario`, `locations`, `locationsPercents`, `scriptHash`, `durationIsNotConfigured`, `usersNotConfigured`, `iterationAndDurationDisabled` |
| `scenarios` | Kept; file paths rewritten to bare names (CP:135-153) | Used as written. The execution's `scenario` refers to it by name (I for a YAML test; L for JMX, where BlazeMeter made `default-scenario-<test id>`) |
| `modules` | Unused modules deleted; `class` removed unless `send-to-blazemeter: true` (CP:319-334); `jmeter.path`, `gatling.path` and other tool `path` keys, `console.disable`, `blazemeter`/`cloud` `address`/`data-address`/`token` deleted (CP:63-102) | Merged over BlazeMeter's. A `path` that does not exist in the image makes Taurus install the tool (network). I |
| `settings` | `artifacts-dir`, `aggregator`, `proxy`, `check-updates` deleted (CP:52-57) | `settings.env` merges and wins (see above). Do not set `artifacts-dir`: Jetpack reads `/tmp/artifacts` (TAURUS_CLOUD_INTERNALS, Results path). I |
| `reporting` | `blazemeter` reporter removed (CP:275); `passfail` kept "for conversion" and removed locally after upload (CP:276, 289) | Appended. BlazeMeter sets `modules.passfail.class: bzt.engine.Reporter` (a no-op), so `passfail` criteria do not run on the engine (L). The CLI's test status uses BlazeMeter failure criteria (CP:486-500). I: BlazeMeter converts `passfail` criteria to failure criteria |
| `services` | Kept; an `unpacker` (`run-at: local`) is added for each uploaded folder (CP:174-177) | Appended to `cloud-utils`, `s3downloader`, `timelimit` and others (CFG:98-134; L) |
| `provisioning` | Removed (CP:103) | Forced to `local` (FO:2) |
| `included-configs` | Removed; Taurus already merged the files locally (CP:58) | The launcher downloads the test files and deletes `execution` from each included file (U:272-315). D says it is not supported; see disagreements |
| `cli`, `cli-aliases`, `install-id`, `version` | Removed (CP:59-62) | — |
| `locations`, `locations-weighted` (top level) | Top-level `locations` is checked when an execution has none (CT:111-112) | Server-side keys. Taurus code never reads `locations-weighted` (only the linter list, linter.py:248, and const.py:3). M |

**`run-at`.** A service or reporter with `run-at: X` runs only where
`provisioning` equals `X` (EM:90-99). On the engine, provisioning is `local`, so
`run-at: local` items run on the engine and `run-at: cloud` items run only in
the laptop's `bzt -cloud` process. In the UI path, `run-at: cloud` items never
run. M; D agrees ("Counterintuitively, `local` means the cloud worker").

### 5.3 Locations

| Location kind | Id in YAML | Source |
|---|---|---|
| AWS | `us-east-1`, `eu-west-1`, … | D (help: Get the Location Name) |
| Google Cloud | zone names, e.g. `us-east4-a`, `us-central1-a` | D; `us-central1-a` is Taurus's `modules.cloud.default-location` (BASE:196) |
| Azure | `azure-east-us-2`, … | D |
| Private location | `harbor-<harbor-id>` (the location's id, 24 hex) | D; L (`harbor-6a76…eb4: 1` in the custom config) |

- `bzt -locations -o modules.cloud.token=<key>` lists the ids, private
  locations included, and exits (alias BASE:133-137; CP:367-379, `include_private=True`). M
- With `-cloud`, an id that the workspace does not have stops the run:
  "Invalid location requested" (CT:138-142). M
- With no `locations`, `-cloud` uses `default-location` if the workspace has
  it, else the first sandbox location that is not functional-only, else the
  first location by id, with weight 1 (CT:113-136). Name the location; do not
  rely on the default. M
- For a UI or API test, put `locations` in the YAML. For a taurus-script test,
  `PATCH /tests/{id}` with new `executions` is silently dropped, so the YAML is
  the only place the location lives (repo `api.py` `point_test_at_location`,
  `create_smoke_test`; measured in this project).

### 5.4 How load splits across locations and engines

| Item | Rule | Mark |
|---|---|---|
| `concurrency`, `throughput` | **Total** for the execution across all locations and engines, not per engine | D (Taurus Cloud) |
| `concurrency: {local: 5, cloud: 500}` | Each provisioning reads its own value (EM:338-345, `ensure_is_dict` per provisioning). `-cloud` sends only the `cloud` value; a missing `cloud` value deletes the key (CP:354-359). A scalar is used for both | M |
| `locations: {a: 3, b: 2}`, `locations-weighted` absent or `true` | Values are **weights**: 20 users go 12 to `a` and 8 to `b`. BlazeMeter picks the engine count per location from its users-per-engine limit | D (help: configure engines) |
| `locations-weighted: false` | Values are **engine counts**: 3 + 2 engines, and the total splits evenly, 4 users per engine | D |
| Users per engine | Public cloud default 500 | D |
| Users per engine, private location | The location's `threadsPerEngine`. The engines a run needs must fit in agents × `slots`, or the test does not start | I (this project's sizing model, `core.account_capacity`) |
| Per-engine value | Each engine's custom config holds its own share in `execution.concurrency`; the live 1-engine run had `concurrency: 1`, `locationsPercents: {harbor-…: 100}` | L (one engine only); I (division) |
| Engine identity | `settings.env` gets `TAURUS_SESSIONS_INDEX/TOTAL`, `TAURUS_EXECUTIONS_INDEX/TOTAL`, `TAURUS_LOCATIONS_INDEX/TOTAL`, **1-based** (`1` of `1` in the live run) | L |

Use the index variables to partition data:

- In YAML strings, `${TAURUS_SESSIONS_INDEX}` expands, because Taurus expands
  `${NAME}` only for names in `settings.env` (EN:759-771, EH:20-31), and
  BlazeMeter puts these names there. On a laptop the string stays literal. M
- In a script, read the OS environment with a default, for example
  `int(os.environ.get("TAURUS_SESSIONS_INDEX", "1"))`, or in JMeter
  `${__groovy(System.getenv('TAURUS_SESSIONS_INDEX') ?: '1')}`. I
- Do **not** define these names in your own `settings.env`: your value
  overrides BlazeMeter's on every engine. I (merge order)

**CSV split (M, BZ:717-774; CFG:87-89).** The `split-files` service is off in
the image. BlazeMeter turns it on (D: the "split CSV files" option under the
script preview). Each engine keeps lines where `line_number % num-engines ==
engine-index`, line numbers from 1; the full file stays as `<file>.full`. With
no `files-to-split`, it splits every `*.csv` in `/tmp/artifacts` and in the
shared folders. A header line goes to one engine only, so a split CSV must have
no header row; give the column names in `variable-names`. I. Whether
`engine-index` is 0-based was not observed: if it is 1-based, the last engine
gets no lines. I

### 5.5 Files: what to upload and how to name it

| Rule | Mark |
|---|---|
| The engine downloads every test file to `/tmp/artifacts`, the working directory, and keeps any sub-path in the object key (BZ:660-701). Test files are a flat list, so refer to each file by its **bare name** (`users.csv`, not `data/users.csv` or `/home/me/users.csv`) | M (download); I (flat list); D (troubleshooting page: no absolute paths) |
| A `.zip` upload is unzipped in `/tmp/artifacts` before the run (BlazeMeter adds `find . -name '*.zip' -exec unzip -o`). Use a zip to keep a folder tree, for example a Gatling `simulations/` folder or Python packages | L (custom config) |
| Shared folders arrive as `/tmp/artifacts/<folder>/<file>`, only for folders the test selects (`shared-folders`). Refer to them as `MyTeamFolder/data.csv` | M (BZ:680-688); D |
| `-cloud` uploads what each executor reports as resources (CP:109-133, EM:421-425): the `script`; `execution.files`; for JMeter, `data-sources` paths, `body-file`, `upload-files`, `jsr223` `script-file` (requests_model.py:433-460), and the CSV and other files named in a JMX, which it rewrites to bare names. For Gatling, the script and `additional-classpath`. For Locust, Selenium and most others, only the script | M |
| A file Taurus cannot detect (a module that the locustfile imports, a Gatling feeder, a file a script opens) goes in `execution.files` | M; D |
| `-cloud` refuses a resource that the config text does not name ("Following files can't be handled in cloud") and two files with one base name in different folders ("occurs more than one time") | M (CP:123-128, 140-146) |
| A path that holds `${…}` is not uploaded by `-cloud` (CP:118-119, 131). Upload it yourself | M |
| A folder in `files` or `script` is zipped by `-cloud` and unpacked on the engine (CP:155-179) | M |
| `delete-test-files` (default `true`) deletes the test's old files before `-cloud` uploads (CP:278) | M |

### 5.6 Executor settings that BlazeMeter sets or overrides

| Setting | Under BlazeMeter | Mark |
|---|---|---|
| `modules.jmeter.version` | BlazeMeter writes the UI choice (`'5.5'`, `version-type: stable`; 5.6.3 is the other copy in the image). Your value wins. A version not in `/shared/.bzt/jmeter-taurus/` makes Taurus download JMeter at run time | L; I (download) |
| JMeter heap | BlazeMeter puts `JVM_ARGS` in `settings.env`. Your `settings.env.JVM_ARGS` replaces it. `modules.jmeter.memory-xmx` appends `-Xmx<v>` to `JVM_ARGS` (JM:315-319), and the JVM uses the last `-Xmx` | L; M; I (last wins) |
| JMeter auto-detect | `TAURUS_JMETER_DISABLE_AUTO_DETECT: true` | L |
| JMeter plugins | Nine `jpgc` plugins are in `lib/ext`. Another plugin downloads at run time from `jmeter-plugins-fallback.blazemeter.com` or `jmeter-plugins.org` | TAURUS_CLOUD_INTERNALS, Network |
| Gatling | `version-switch` sets `modules.gatling.path` to `~/.bzt/gatling-taurus/<version>/bin/gatling.sh`; only 3.9.5 exists. Another version logs "Path not exists" and Taurus installs it (network) | M (BZ:584-596); I |
| Java | `modules.version-switch.switch-java: 8 \| 11 \| 17 \| 21 \| 25` runs `update-java-alternatives` with no root. Default `java` is 8 | M (BZ:597-611; `/usr/lib/jvm/.java-1.<v>.0-openjdk-amd64.jinfo`) |
| Headers | `modules.forced-headers.headers` (or service parameters) merge into every scenario's `headers` | M (forcedheaders.py:7-15) |
| Host overrides | `modules.cloud-utils.hosts` is a list of `"<ip> <name>"` lines written to `hosts_override`; your list appends to the image's two lines (`google.com`, `blazemeter.com` → 127.0.0.1). No root | M (BZ:313-319, CFG:15-17); I (append) |
| Labels | `consolidator.ignore-labels: [_#ignore*]`; labels that start with `_#ignore` are not reported. BlazeMeter sets `generalize-labels: 1500` | M (CFG:32-36, FO:9-11); L |
| Console | `modules.console.disable: true` | M (CFG:30-31) |
| Duration cap | `timelimit` ends the run at the longest execution duration + 10 s + `graceful-shutdown-delay`; with no duration, after `default-limit` | M (timelimiter.py:17-34); L (values) |
| Load at run time | `dynjmx` turns each Concurrency Thread Group's target, ramp-up and steps in every JMeter executor's JMX (also the JMX Taurus generates from `requests`) into `${__P(BM_CTG_…)}` properties, so BlazeMeter can change load during the run | M (dynjmx.py:18-27); I (generated JMX) |

### 5.7 Functional and performance tests

- `-cloud` picks the test type: `functionalGui` when the aggregator is
  functional (`-func` alias, BASE:118-123) and the only executor is `selenium`;
  `functionalApi` when functional with other executors; `taurus` otherwise.
  `modules.cloud.test-type` overrides it (CP:251-266). A functional test starts
  with `?functionalExecution=true` (BZA:547-553). M
- For a functional run BlazeMeter adds the `func-execution-overrider` service.
  It merges `concurrency: 1` and `iterations: 1` into every execution (CFG:49-53,
  FEO:21-34). `hold-for` stays, so the run ends after one iteration. M; I
  (when BlazeMeter adds it)
- Functional results go through `func-sender`, not Jetpack
  (TAURUS_CLOUD_INTERNALS, Results path).

### 5.8 Root, network and absent tools

The engine runs as UID 1337, GID 0, with no capabilities, under this project's
`restrict_engines` (TAURUS_CLOUD_INTERNALS, Security posture).

| What the YAML asks for | Needs | Result on a restricted engine |
|---|---|---|
| `net-emulator` service | UID 0 and `NET_ADMIN` for `tc`/`iptables` | Falls back to `trickle` as UID 1337 (see TAURUS_CLOUD_INTERNALS, Executors) |
| `apt-get` in `shellexec` | root | Fails. I |
| `pip install` in `shellexec`, or the `pip-install` service | network to the package index | Works if the network allows it: the image sets `PIP_BREAK_SYSTEM_PACKAGES=1` and a writable `PYTHONUSERBASE=/usr/local/taurus-cloud/python`. `pip-install` installs with `pip install -t` into the artifacts dir (`temp: true`, the default) or `~/.bzt` (SVC:132-155) and skips packages already installed. M (image config, SVC); I (result) |
| A tool version, JMeter plugin or Gatling version not in the image | network | Taurus downloads it at run time. On an air-gapped location the run fails |
| Playwright with its own npm dependencies | `registry.npmjs.org` | TAURUS_CLOUD_INTERNALS, Changes to Taurus |
| `switch-java` | — | Works without root |

**Limited server mode (M, LIM:9-71).** `bztcustom.limiter.LimitedLocalProvisioning`
caps each execution at `concurrency-limit` 100, `rps-limit` 50 and
`duration-limit` 5 min (it cuts `hold-for`, then `ramp-up`, and sets `hold-for:
5m` when there is no duration). No file in the image selects it: it applies only
when BlazeMeter's run config sets `modules.local.class` to it. I: this is for
restricted (free or trial) plans. It was not seen on a private location.

### 5.9 Secrets

| Executors in BlazeMeter's execution | Where the launcher puts `BZM_SECRET_<name>` (U:242-269) | How the YAML refers to it |
|---|---|---|
| All `jmeter` | `modules.jmeter.properties` only | `${__P(BZM_SECRET_<name>)}` (JMeter resolves it at run time) |
| None `jmeter` | `settings.env` only | `${BZM_SECRET_<name>}` in YAML strings (expanded by Taurus); `os.getenv("BZM_SECRET_<name>")` in code |
| Mixed, or no executor named | both | either |
| `selenium` in the uploaded YAML | also replaces each `${__P(BZM_SECRET_<name>)}` string in the original config with the value (U:365-366, 377-392) | `${__P(…)}` in Selenium action text |

- `${__P(BZM_SECRET_pw,changeme)}` gives `changeme` on a laptop, where the
  property does not exist. This keeps one YAML for both places. I (JMeter
  `__P` default)
- For non-JMeter executors, BlazeMeter documents `secrets: [<name>]` and an
  optional `vault-integration: <id>` in the scenario. Taurus ignores these keys. D
- At most 50 secrets per test. D
- Masking, the proxy and the listening port: TAURUS_CLOUD_INTERNALS, Secrets.

### 5.10 `modules.cloud` keys (CLI path only)

`modules.cloud` merges `modules.blazemeter`'s settings under its own
(CP:209-216), so a key in either place works.

| Key | Default | Effect | Source |
|---|---|---|---|
| `token` | — | `<id>:<secret>`; required ("You must provide API token") | CP:399, 405-406 |
| `address`, `timeout`, `request-logging-limit` | client defaults | API client | CP:397-400 |
| `account`, `workspace`, `project` | user's defaults | name or numeric id; a missing project name is created | PF:80-148, 168-171 |
| `test` | `Taurus Cloud Test` | name, numeric id, or a full test URL | CP:249; PF:172-191 |
| `launch-existing-test` | `true` when `execution` is empty | start the named test without upload | CP:245-246; PF:173 |
| `default-location` | `us-central1-a` | used when no `locations` | BASE:196; CT:119-136 |
| `dump-locations` | `false` | list locations and exit (`-locations`) | CP:367-379 |
| `delete-test-files` | `true` | delete old test files before upload | CP:278 |
| `detach` | `false` | start and exit (`-detach`) | CP:242, 433-435; BASE:114-117 |
| `check-interval` | `5s` | status poll | CP:200, 243 |
| `browser-open` | `start` | `start`, `end`, `both`, `none` | CP:195, 241, 413, 474 |
| `public-report`, `report-name`, `send-report-email` | `false`, —, `false` | report options; `report-name: ask` prompts | CP:244, 284-286; PF:206 |
| `cloud-mode` | none | written as the test's `configuration.executionType` (this project uses `taurusCloud`) | CT:171; PF:203 |
| `dedicated-ips` | `false` | adds top-level `dedicated-ips: true` | CP:361-362; PF:204 |
| `test-type` | auto | `taurus`, `functionalApi`, `functionalGui` | CP:251; CT:27-29 |

After the run, `-cloud` raises the BlazeMeter session errors, the failed
failure criterion ("Cloud failure criterion … was met"), and a failed functional
summary, so the laptop's exit code reflects the cloud result (CP:467-514). M

### 5.11 Checklist: one YAML for a laptop and a private location

1. Name each file by its bare name. Put every file in the same folder as the
   YAML, and upload them all with the test. Use a zip for a folder tree.
2. List every file that Taurus cannot detect in `execution.files`.
3. Put `locations: {harbor-<harbor-id>: 1}` in each execution. A laptop ignores it.
4. Use `concurrency: {local: 2, cloud: 200}` to keep the laptop run small.
   Remember that the cloud value is the total for all engines.
5. Set `ramp-up` and `hold-for` (or `iterations`). They become the BlazeMeter
   duration; the UI load settings disappear for a YAML test (D).
6. Keep the YAML a single plain document: no `---` documents, no custom tags.
7. Do not set `provisioning`, `settings.artifacts-dir`, `settings.proxy`,
   `modules.<tool>.path`, `modules.cloud-utils`, or the `TAURUS_*_INDEX`
   variables. Do not use `~reporting` or `~services`.
8. Do not add the `blazemeter` reporter. BlazeMeter collects results itself (D;
   `-cloud` removes it, CP:275).
9. Set `settings.env.JVM_ARGS` only when you mean to replace BlazeMeter's heap.
10. Ask only for tool versions in the image (JMeter 5.5 or 5.6.3, Gatling
    3.9.5) and plugins in `lib/ext` when the location has no internet access.
11. Refer to secrets as `${__P(BZM_SECRET_<name>,<local default>)}` (JMeter)
    or `os.getenv("BZM_SECRET_<name>", "<local default>")` (code).
12. Check the run: `admin-artifacts.zip` holds `effective.yml`, the merged
    config that the engine ran (TAURUS_CLOUD_INTERNALS, Shutdown).

### 5.12 Examples

Each example runs with `bzt <file>.yml` on a laptop and as a BlazeMeter Taurus
test with the listed files uploaded. Replace `<harbor-id>`.

**JMeter, requests-based (upload `api.yml`, `users.csv`):**

```yaml
execution:
- executor: jmeter
  concurrency:
    local: 2
    cloud: 200            # total for all engines in all locations
  ramp-up: 1m
  hold-for: 5m
  scenario: reserve
  locations:
    harbor-<harbor-id>: 1

scenarios:
  reserve:
    default-address: https://blazedemo.com
    think-time: 500ms
    headers:
      User-Agent: taurus-opl
    data-sources:
    - path: users.csv     # bare name: the file sits in /tmp/artifacts
      variable-names: username,city
      loop: true
    requests:
    - url: /reserve.php
      method: POST
      label: reserve
      body:
        fromPort: ${city}
        toPort: London
        user: ${username}
        token: ${__P(BZM_SECRET_api_token,local-token)}
      assert:
      - contains: ['200']
        subject: http-code

modules:
  jmeter:
    version: 5.6.3        # in the image; another version downloads
```

**Selenium through Apiritif (upload `ui.yml`):**

```yaml
execution:
- executor: selenium
  concurrency:
    local: 1
    cloud: 10
  ramp-up: 30s
  hold-for: 5m
  scenario: ui
  locations:
    harbor-<harbor-id>: 1

scenarios:
  ui:
    browser: Chrome
    timeout: 10s
    requests:
    - label: home
      actions:
      - go(https://blazedemo.com/)
      - waitForByCss(input.btn-primary, visible): 10s   # two arguments; see disagreements
      - clickByCss(input.btn-primary)
      - assertTitle(BlazeDemo - reserve)

modules:
  selenium:
    options:
      arguments: [--headless=new]   # the headless key has no effect with Selenium 4
```

A functional run of this file (`bzt ui.yml -cloud -func`, or a GUI Functional
test) forces 1 user and 1 iteration (FEO). The location must offer the
functionality the test type needs.

**Locust (upload `locust.yml`, `locustfile.py`, `helpers.py`):**

```yaml
execution:
- executor: locust
  concurrency:
    local: 5
    cloud: 500
  ramp-up: 2m
  hold-for: 10m
  scenario: shop
  files:
  - helpers.py            # imported by the locustfile; Taurus does not detect it
  locations:
    harbor-<harbor-id>: 1

scenarios:
  shop:
    default-address: https://blazedemo.com   # becomes --host
    script: locustfile.py
    secrets:              # BlazeMeter key (D); Taurus ignores it
    - api_token
```

```python
# locustfile.py
import os
from locust import HttpUser, task, between
from helpers import pick_city

ENGINE = int(os.environ.get("TAURUS_SESSIONS_INDEX", "1"))   # 1-based on BlazeMeter
TOKEN = os.environ.get("BZM_SECRET_api_token", "local-token")

class Shopper(HttpUser):
    wait_time = between(1, 2)

    @task
    def reserve(self):
        self.client.post("/reserve.php", data={"fromPort": pick_city(ENGINE)},
                         headers={"Authorization": f"Bearer {TOKEN}"}, name="reserve")
```

### 5.13 Documentation that disagrees with the code

| # | Documentation says | Code or live run shows |
|---|---|---|
| 1 | Taurus Cloud: "Only the following config sections are passed into the cloud: `scenarios`, `execution`, `services`" | `-cloud` sends everything except a block list (CP:51-105, 348): `modules`, `settings`, `reporting` and others reach the engine |
| 2 | Taurus Cloud: worker index variables `TAURUS_INDEX_ALL`, `TAURUS_INDEX_EXECUTION`, `TAURUS_INDEX_LOCATION` | The live run config has `TAURUS_SESSIONS_INDEX/TOTAL`, `TAURUS_EXECUTIONS_INDEX/TOTAL`, `TAURUS_LOCATIONS_INDEX/TOTAL` (L) |
| 3 | Taurus Cloud: "Cloud workers execute Taurus in an isolated virtualenv" | The engine runs the system Python 3.12 with `PIP_BREAK_SYSTEM_PACKAGES=1` (image config) |
| 4 | Taurus Cloud: `dedicated-ips` under `modules.blazemeter` | Read from `modules.cloud` (PF:204), which merges `modules.blazemeter` (CP:209-216); both work |
| 5 | Taurus Cloud: `locations-weighted` is an execution option that Taurus applies | No Taurus code reads it; the linter lists it as a top-level key (linter.py:248). BlazeMeter's server applies it (D, help center) |
| 6 | BlazeMeter "Create a Taurus test": `included-configs` is not supported | The launcher downloads included files and removes their `execution` (U:272-315). Untested; merging into one YAML is still the safe choice |
| 7 | Taurus Apiritif docs: `waitForByCSS(.controls)` with one argument | The generator requires two (`selector, condition`) and raises "Incorrect amount of arguments" (\_apiritif/generator.py:249-253) |

### 5.14 Open questions

- Which `execution` keys BlazeMeter copies from an uploaded YAML into the
  custom config for a Taurus test (`iterations`, `throughput`, `steps`,
  `files`, `executor` options). Only a JMX run was captured. Read
  `taurus-custom-config.yml` of a YAML run to close this.
- Whether `split-files.engine-index` is 0-based or 1-based.
- Whether BlazeMeter splits `concurrency` evenly per engine on a private
  location, and how it rounds.

Sources: code under `$S/bzt/modules/blazemeter`, `$S/bztcloud`, `$S/bztcustom`,
`$S/pyscripts`; live custom config of 2026-10-01; repo `bzm_opl_gen/api.py`;
https://gettaurus.org/docs/Cloud/ (source
https://github.com/Blazemeter/taurus/blob/master/site/dat/docs/Cloud.md);
https://help.blazemeter.com/docs/guide/performance-create-taurus-test.html;
https://help.blazemeter.com/docs/guide/performance-taurus-configure-engines.html;
https://help.blazemeter.com/docs/guide/api-get-the-location-name.html;
https://help.blazemeter.com/docs/guide/test-data-with-taurus-scripts.html;
https://help.blazemeter.com/docs/guide/performance-advanced-secrets.htm;
https://help.blazemeter.com/docs/answers/answers-performance-troubleshoot-taurus.html.

## Part 6: Checking a YAML, and open questions

### 6.1 Check a YAML before you upload it

1. `bzt my.yml -lint` reports unknown keys, typos and missing scenarios, then
   exits (1.3.8).
2. `bzt my.yml -o execution.0.concurrency=1 -o execution.0.hold-for=30s` runs
   it small on a workstation (1.3.4).
3. Read `<artifacts>/effective.yml`: it is the configuration Taurus ran, after
   every merge. On BlazeMeter it is in `admin-artifacts.zip` (TAURUS_CLOUD_INTERNALS,
   Shutdown).
4. For JMeter in requests mode, open `requests.jmx` in the JMeter GUI to see
   what Taurus built. For Selenium, read `test_requests.py`. For Gatling, read
   `TaurusSimulation_<id>.scala`.
5. On a closed network, keep to the tools, versions and plugins in the image
   ([Which executor to use](#which-executor-to-use), 2.2).

### 6.2 Open questions

- Which `execution` keys BlazeMeter copies from an uploaded Taurus YAML into
  the run config (`iterations`, `throughput`, `steps`, `files`). Only a JMX
  test was captured.
- Whether `split-files.engine-index` is 0-based or 1-based.
- How BlazeMeter divides `concurrency` across engines on a private location,
  and how it rounds.
- Whether `nunit` and `xunit` run at all on a BlazeMeter engine.
- How `libhostspriv.so` matches a host name (TAURUS_CLOUD_INTERNALS).
- Whether `${__P(BZM_SECRET_…)}` replacement for a Selenium YAML also works
  inside `actions` strings that hold other text.
