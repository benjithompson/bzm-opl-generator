# How BlazeMeter runs a Taurus test

This page gives the rules that a test author must know. Each rule comes from
the engine code (BlazeMeter engine image `v4:2.4.540-reduced`, Taurus 1.17.1)
or from a live run. The full evidence is in
[`TAURUS_BZT_INTERNALS.md`](../../TAURUS_BZT_INTERNALS.md) and
[`TAURUS_CLOUD_INTERNALS.md`](../../TAURUS_CLOUD_INTERNALS.md).

Marks: **M** = read in the engine code or image. **L** = seen in a live run.
**D** = BlazeMeter or Taurus documentation only. **I** = inferred, not
observed.

## What happens to your files

1. BlazeMeter copies every test file into `/tmp/artifacts` on each engine.
   This is the working directory. The file list is flat. (M)
2. BlazeMeter unzips each `.zip` file in `/tmp/artifacts` before the run. Use
   a zip to keep a folder tree. (L)
3. BlazeMeter **deletes the `execution` block** from your YAML. It writes its
   own `execution` block from the test settings and from your YAML values.
   (M, L) On a BlazeMeter run of the `jmeter-jmx` example, the engine's
   copy of the YAML held only `scenarios`, and the run used the YAML's
   1 user for 1 minute. (L)
4. Taurus then loads three files in this order: BlazeMeter's config, your
   YAML, and a final override file. Your keys win over BlazeMeter's keys.
   Lists (`reporting`, `services`) append. (M, L)
5. The engine runs `bzt` as user 1337 with no root and no Linux capabilities.
   (M, L)

## Which BlazeMeter test type

| Test type | Main file | Notes | Mark |
|---|---|---|---|
| Performance | A Taurus YAML, or a JMX, `.scala`, k6 or Playwright file alone | Any executor. With a YAML as the main file, the YAML sets the load. | D |
| GUI Functional (script mode) | A Taurus YAML with `executor: selenium` and inline `actions` | No `script:` reference. Runs 1 user, 1 iteration. | D, M |
| Performance, browser test | A Selenium YAML | At most 4 browser users per engine. | D |
| End User Experience monitoring | A JMX plus a Selenium YAML | Pro plan or higher, at least 4 engines, no private location with more than one agent. | D |

The first uploaded file with a supported extension becomes the main file.
Click another file to change it. (D)

## Rules for the YAML

| # | Rule | Why | Mark |
|---|---|---|---|
| 1 | Write one plain YAML document. Use no `---` separators and no custom tags. | The launcher reads the file with `yaml.safe_load`. When that fails, it runs an **empty** config and gives no error. | M |
| 2 | Refer to each file by its bare name: `users.csv`, not `data/users.csv` or `/home/me/users.csv`. | Files arrive flat in `/tmp/artifacts`. | M, D |
| 3 | Name files with letters, digits, `_`, `-` and `.` only: no spaces. Keep each file under 100 MB. Names are case-sensitive. | BlazeMeter's upload page asks for letters, digits, `_` and `-`; its own Playwright page uses `playwright.config.ts` and `example.spec.ts`, so a dot in the name is accepted there. The upload API accepted `blazedemo.spec.ts` and `playwright.config.ts`, and the test ran. | D, L |
| 4 | Set the load in the YAML: `concurrency`, `ramp-up`, `hold-for` or `iterations`. | When a Taurus YAML is the main file, the UI hides its load settings and uses the YAML values. | D |
| 5 | Read `concurrency` as the **total** for all engines and locations. | BlazeMeter divides it across engines. | D |
| 6 | Put every file the YAML or script uses in the test, in the same upload. | The engine has only the uploaded files. | M |
| 7 | Do not set `provisioning`, `settings.artifacts-dir`, `settings.proxy`, `modules.<tool>.path`, `modules.cloud-utils`, or the `TAURUS_*_INDEX` variables. | BlazeMeter sets them. Your value wins and breaks the run. | M, I |
| 8 | Do not write `~reporting`, `~services` or a `blazemeter` reporter. | They remove or duplicate BlazeMeter's result path. | M, I |
| 9 | Use BlazeMeter failure criteria, not the Taurus `passfail` reporter. | BlazeMeter replaces `passfail` with a no-op on the engine. | L |
| 10 | Merge everything into one YAML. Do not depend on `included-configs`. | BlazeMeter documents it as not supported. | D |
| 11 | On a closed network, use only the tool versions and plugins in the engine image. | Any other version or plugin downloads at run time. | M |
| 12 | Name the location in each execution: `locations: {<location-id>: 1}`. A private location id is `harbor-<24 hex>`; a public one is a cloud zone such as `us-east4-a`. `bzt -locations -o modules.cloud.token=<key-id>:<secret>` lists them. | The UI hides Load Distribution for a YAML test. A laptop ignores `locations`. | M, D |

## What BlazeMeter sets for you

| Item | Value on the engine | Mark |
|---|---|---|
| JMeter version | The UI choice: `5.5` (default) or `5.6.3`. A YAML `modules.jmeter.version` wins. | L |
| JMeter heap | `settings.env.JVM_ARGS`, about 81 % of the engine memory (`-Xmx6656m` at 8 GiB). | L |
| Java for JMeter, JUnit, Gatling | Java 8. Change it with `modules.version-switch.switch-java: 11` (or 17, 21, 25). | M |
| Display | Xvfb runs on every engine at 1024x768. Browsers do not need headless mode. | L |
| Engine identity | `TAURUS_SESSIONS_INDEX`, `TAURUS_SESSIONS_TOTAL` (1-based) and the same for `EXECUTIONS` and `LOCATIONS`, in `settings.env`. | L |
| Functional run | A GUI Functional or API Functional test forces `concurrency: 1` and `iterations: 1`. | M |
| Host names | `google.com` and `blazemeter.com` resolve to `127.0.0.1` on the engine. A test cannot sample them. | L |
| Results | BlazeMeter collects results itself. You add no reporter. | L |

## Engine tools

The engine image holds these tools. A test that uses only these needs no
network access except to BlazeMeter and the system under test. (M)

| Tool | Version |
|---|---|
| JMeter | 5.5 (default), 5.6.3; plugins `jpgc-casutg`, `-dummy`, `-ffw`, `-fifo`, `-functions`, `-json`, `-perfmon`, `-prmctl`, `-tst` |
| Gatling | 3.9.5 (Scala), on Java 8 |
| Python | 3.12.3 with Locust 2.46, Molotov 2.6, Apiritif 1.1.3, pytest 9.1, Robot Framework 7.5 + SeleniumLibrary 6.9, Selenium 4.49, requests 2.34 |
| Browsers | Chrome 154 + chromedriver, Firefox 156 + geckodriver 0.37 |
| Java | 8 (default), 11, 17, 21, 25; JUnit 4.13.2 and 5.10.3, TestNG 7.10.2 (without its `jcommander` and `slf4j-api` jars); **no Selenium Java jars** |
| Node | 20.20; Mocha 11.7, selenium-webdriver 4.23 (JS), Newman 6.2, Playwright 1.63 (Chromium, Firefox, WebKit) |
| Native | k6 2.3, ApacheBench 2.3, Siege 4.0.7, Tsung 1.7 |

Not in the image: Selenium Java jars, Edge, Safari, Appium, rspec, the JMeter
plugins for WebSocket, HTTP/2, gRPC, MQTT and WebDriver. A JMX that needs one of
these plugins downloads it at run time from `jmeter-plugins.org`. (M)

## Secrets

BlazeMeter secrets reach the engine as `BZM_SECRET_<name>`. (M)

| Executor | Use the secret as |
|---|---|
| JMeter (all executions JMeter) | `${__P(BZM_SECRET_<name>,<local default>)}` |
| Any other executor | `${BZM_SECRET_<name>}` in YAML strings; `os.getenv("BZM_SECRET_<name>", "<local default>")` in Python; `process.env.BZM_SECRET_<name>` in Node |

## Data across engines

- A test with more than one engine runs the same files on each engine. Each
  engine reads the whole CSV unless the test turns on "split CSV files". (M)
- With split on, engine *n* keeps every line whose number modulo the engine
  count equals *n*. A header line goes to one engine only. Use CSV files with
  **no header row** and name the columns in `variable-names`. (M, I)
- To partition data in code, read `TAURUS_SESSIONS_INDEX` (1-based). (L)

## How long an engine takes

A 60-second JMeter test used 2 min 9 s on one engine: about 30 s to start and
about 30 s to upload results after the load ends. (L)

On a public location, a 1-minute test took 3 to 4 minutes from start to the
end of the report. (L)

## Engines per execution

BlazeMeter ran each item of `execution` on its own engine: a YAML with a
JMeter and a Selenium execution used two engines. (L)
