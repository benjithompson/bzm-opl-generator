# Examples

One folder per executor. Each folder holds `test.yml` and only the files its
test needs. Every test goes to `https://blazedemo.com`, BlazeMeter's demo
site, at 1 or 2 users. Copy a folder, then change the host and the steps.

To use one on BlazeMeter: create a Performance test (or a GUI Functional test
for `selenium-yaml`), upload `test.yml` first so it becomes the main file, then
upload the other files of the folder. Add `locations` to the execution
([`../docs/patterns.md`](../docs/patterns.md#run-on-a-named-location)).

## Results in the engine image

Each example ran in BlazeMeter's engine image `v4:2.4.533-reduced` on
2026-10-01, with the files flat in `/tmp/artifacts` as on an engine, and with
`hold-for: 20s`, `ramp-up: 5s` for the load tests. The engine services that
call BlazeMeter were off (`tools/engine-local.yml`). Every example also ran
on BlazeMeter itself: see [Results on BlazeMeter](#results-on-blazemeter).

| Example | Executor | Files to upload | Test type | Exit | Labels reported |
|---|---|---|---|---|---|
| [`jmeter-jmx`](jmeter-jmx/) | jmeter | `test.yml`, `blazedemo.jmx` | Performance | 0 | home, find flights |
| [`jmeter-yaml`](jmeter-yaml/) | jmeter | `test.yml` | Performance | 0 | home, find flights |
| [`selenium-yaml`](selenium-yaml/) | selenium | `test.yml` | GUI Functional or Performance | 0 | home, find flights |
| [`recording-combined`](recording-combined/) | jmeter + selenium | `test.yml` | Performance | 0 | home, find flights, ux home, ux find flights |
| [`selenium-python`](selenium-python/) | selenium (apiritif runner) | `test.yml`, `test_blazedemo.py` | Performance | 0 | test_find_flights |
| [`robot`](robot/) | selenium (robot runner) | `test.yml`, `blazedemo.robot` | Performance | 0 | Find Flights |
| [`playwright`](playwright/) | playwright | `test.yml`, `playwright.config.ts`, `blazedemo.spec.ts` | Performance | 0 | find flights |
| [`apiritif`](apiritif/) | apiritif | `test.yml` | Performance | 0 | each URL |
| [`pytest`](pytest/) | pytest | `test.yml`, `test_blazedemo.py` | Performance | 0 | test_home, test_find_flights |
| [`locust`](locust/) | locust | `test.yml`, `locustfile.py` | Performance | 0 | home, find flights |
| [`molotov`](molotov/) | molotov | `test.yml`, `loadtest.py` | Performance | 0 | home |
| [`gatling`](gatling/) | gatling | `test.yml`, `BlazedemoSimulation.scala` | Performance | 0 | home, find flights |
| [`junit`](junit/) | junit | `test.yml`, `BlazedemoTest.java` | Performance | 0 | homePageLoads |
| [`testng`](testng/) | testng | `test.yml`, `BlazedemoTest.java`, `jcommander.jar`, `slf4j-api.jar` | Performance | 0 | homePageLoads |
| [`mocha`](mocha/) | mocha | `test.yml`, `test.js` | Performance | 0 | home page loads |
| [`newman`](newman/) | newman | `test.yml`, `blazedemo-collection.json` | Performance | 0 | home |
| [`k6`](k6/) | k6 | `test.yml`, `script.js` | Performance | 0 | the URL |
| [`ab`](ab/) | ab | `test.yml` | Performance | 0 | the URL (response time reads 0) |
| [`siege`](siege/) | siege | `test.yml` | Performance | 0 | each URL |

"Exit 0" means Taurus ended normally and every label had 100 % success.

## Results on BlazeMeter

All 19 examples ran as Taurus Performance tests on BlazeMeter on 2026-10-01:
account "BlazeMeter SE Demo", workspace "Ben T", project `bzm-test-kit`,
location `us-east4-a` (public, Google). Each uploaded YAML got
`locations: {us-east4-a: 1}` and was cut to 1 user (`concurrency: 1`, no
`ramp-up`, `hold-for: 1m`); examples with `iterations: 1` kept it. The other
files were uploaded unchanged.

| Example | Samples | Errors | Run (start to report end) |
|---|---|---|---|
| `jmeter-jmx` | 94 | 0 | 237 s |
| `jmeter-yaml` | 43 | 0 | 217 s |
| `selenium-yaml` | 2 | 0 | 172 s |
| `recording-combined` | 84 | 3 (see below) | 2 engines |
| `selenium-python` | 1 | 0 | 167 s |
| `robot` | 1 | 0 | 195 s |
| `playwright` | 1 | 0 | 190 s |
| `apiritif` | 42 | 0 | 284 s |
| `pytest` | 102 | 0 | 258 s |
| `locust` | 56 | 0 | 254 s |
| `molotov` | 157 | 0 | 252 s |
| `gatling` | 45 | 0 | 261 s |
| `junit` | 173 | 0 | 246 s |
| `testng` | 1 | 0 | 322 s |
| `mocha` | 1 | 0 | 221 s |
| `newman` | 1 | 0 | 216 s |
| `k6` | 46 | 0 | 256 s |
| `ab` | 172 | 0 | 235 s |
| `siege` | 62 | 0 | 229 s |

Every engine log ended with `Done performing with code: 0`.

- `recording-combined`: 81 of 84 samples passed. 1 JMeter request got HTTP
  429 from the demo site, and 2 browser steps timed out waiting for an
  element. blazedemo.com is a shared demo site and limits the request rate.
  That the browser time-outs came from the same limit is inferred, not
  measured.
- The first runs of both Selenium YAML tests had an assertion straight after
  a click; in the combined test it read the old page title 2 times in 42.
  Both examples now wait for an element of the next page first.
- `testng` ran with the uploaded `jcommander.jar` and `slf4j-api.jar` and the
  Java 11 switch. `playwright` ran with no `package.json`.

## Not included

`nunit`, `xunit` and `tsung` are left out: see "Executors to avoid" in
[`../docs/executors.md`](../docs/executors.md#executors-to-avoid-on-blazemeter).
