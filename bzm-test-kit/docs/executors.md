# Executors: which one, and what each one needs

Each executor below has a working example in [`../examples/`](../examples/).
Every example ran in the BlazeMeter engine image (`v4:2.4.533-reduced`) and on
BlazeMeter; the results are in [`../examples/README.md`](../examples/README.md).

## Choose

| You have or want | Use | Example |
|---|---|---|
| A recording from the Chrome extension (JMX) | `jmeter` with `script:` | `jmeter-jmx` |
| HTTP load, no existing script | `jmeter` with `requests:` | `jmeter-yaml` |
| A browser journey with no code | `selenium` with `actions:` | `selenium-yaml` |
| Load and browser timing together | `jmeter` + `selenium` in one YAML | `recording-combined` |
| A Selenium Python script | `selenium` with `script: x.py` | `selenium-python` |
| A Robot Framework suite | `selenium` with `runner: robot` | `robot` |
| A Playwright Test suite | `playwright` | `playwright` |
| A Postman collection | `newman` | `newman` |
| A Locust file | `locust` | `locust` |
| A Gatling simulation | `gatling` | `gatling` |
| A k6 script | `k6` | `k6` |
| API checks written in Python | `pytest`, or `apiritif` for YAML requests | `pytest`, `apiritif` |
| Unit-style checks in Java | `junit` (or `testng`) | `junit`, `testng` |
| API checks in JavaScript | `mocha` | `mocha` |
| A quick single-URL hammer | `ab` or `siege` | `ab`, `siege` |

JMeter is BlazeMeter's main engine: it gives the most load per engine, live
load change during the run, and the richest reports. Choose it for load unless
the team already owns scripts in another tool.

## Load keys each executor honours

`concurrency` is the number of users (or workers). A key that an executor
ignores has no effect and gives no error. (M)

| Executor | concurrency | ramp-up | hold-for | iterations | throughput |
|---|---|---|---|---|---|
| jmeter | yes | yes | yes | yes | yes |
| gatling | yes (script reads it) | yes (script reads it) | yes (script reads it) | yes (script reads it) | yes |
| locust | yes | yes | yes (**required**) | as a request limit | no |
| molotov | yes | yes | yes (**required**) | no | no |
| apiritif, selenium | yes | yes | yes | yes | no |
| pytest | xdist workers | no | yes | yes | no |
| junit | yes | yes | yes | yes | no |
| testng, mocha, robot | no | no | yes | yes | no |
| newman | no | no | no | yes | no |
| playwright | workers | no | yes | yes | no |
| k6 | yes | yes | yes | only with no duration | no |
| ab | yes | no | yes | yes | no |
| siege | yes | no | yes | yes | no |

## Facts per executor

### jmeter

- `script: x.jmx` runs a JMX. `requests:` builds one. Both take `variables`,
  `headers` and `properties` in the scenario.
- A YAML load replaces every enabled thread group with a Concurrency Thread
  Group. setUp and tearDown thread groups are kept.
- Requests mode fetches page resources (images, CSS) unless
  `retrieve-resources: false`.
- `setup` and `teardown` blocks in requests mode crash the build. Use `once`.
- Listeners with a file name stay on and write files on the engine.
- A plugin that is not in the image downloads at run time.

### selenium (YAML actions, or a Python, Robot or Java script)

- Always write `executor: selenium`. It puts chromedriver and geckodriver on
  `PATH`. `executor: apiritif` does not, and Selenium then tries to download a
  driver.
- Set `browser: Chrome`; the default is Firefox.
- In a script, start Chrome with `--no-sandbox` and
  `--disable-dev-shm-usage`. The engine has no root.
- `${__P(...)}` does not work in Apiritif. It knows only `__time`, `__Random`,
  `__RandomString`, `__base64Encode`, `__base64Decode`, `__urlencode`,
  `__UUID`.
- In YAML, extractors and logic blocks (`if`, `loop`) of HTTP mode do not
  work. Use the Selenium actions `if`, `loop`, `foreach`, `loopOverData`.
- A `.py` script must be a `unittest.TestCase` file.

### apiritif (HTTP requests in YAML)

- In a load run, each request is reported by its URL. The request `label`
  and a `transaction` name do not change it: the load writer flattens
  transactions to their requests. Use JMeter when step names matter in a
  load report. (M, `apiritif/loadgen.py`; L, engine image)
- Supports `transaction`, `include-scenario`, `set-variables`, `setup`,
  `teardown`. Not `if`, `loop`, `while`, `foreach`, `once`, `action`.
- `body-file` and `upload-files` are ignored.
- Extractors: `extract-jsonpath`, `extract-regexp`, `extract-xpath`. Give them
  the dict form with `default`.

### pytest

- Each test function is one sample in the report. To report each HTTP call,
  use `apiritif.http` instead of `requests`.
- `concurrency` starts pytest-xdist workers, at most one per CPU of the node.

### robot

- Use `executor: selenium` with `runner: robot` for SeleniumLibrary, so the
  browser driver is on `PATH`.
- Start Chrome with `options=add_argument("--no-sandbox")`.
- `concurrency` is ignored: one Robot process per engine.
- Each run logs "Robot check failed" and tries `pip install chardet<7`
  (apiritif and pytest do the same). On a closed network the install fails,
  the failure is only logged, and the test runs. (M, L engine image)

### locust

- Give `hold-for`. With no duration, the run stops after 10 s.
- `default-address` becomes the Locust host and replaces the script's `host`.
- Do not name the file `locust.py`.
- A module that the locustfile imports must be in `execution.files` when you
  use `bzt -cloud`; in the UI, upload it with the test.

### molotov

- Give `hold-for`. With none, the run ends at once.

### gatling

- The engine has Gatling 3.9.5 only. Another version downloads at run time.
- The simulation must read the load: Taurus passes `concurrency`, `ramp-up`,
  `hold-for` (whole seconds) and `iterations` as Java system properties. See
  [`BlazedemoSimulation.scala`](../examples/gatling/BlazedemoSimulation.scala).
- Set `simulation:` to the class name.
- Gatling compiles every `.scala` and `.java` file in `/tmp/artifacts`. Upload
  no other source files with the test.

### junit and testng

- Taurus compiles the `.java` files with `-source 1.8` and runs them on Java 8.
  Code that needs a newer Java must also set
  `modules.version-switch.switch-java`.
- TestNG 7.10 needs Java 11: set `switch-java: 11`.
- The engine lacks two jars that TestNG 7.10 needs: upload `jcommander.jar`
  (1.82) and `slf4j-api.jar` (1.7.36) from Maven Central and list both in
  `additional-classpath`. Without them every TestNG run fails with
  `NoClassDefFoundError`. (L, engine image)
- JUnit 5 needs `modules.junit.junit-version: 5`.
- The image has no Selenium Java jars. Upload them and list them in
  `additional-classpath`.

### mocha

- Node 20 has `fetch`, so a plain API check needs no package.
- One iteration when neither `iterations` nor `hold-for` is set.

### newman

- Only `iterations` is honoured.
- `globals` as a list of `{key, value}` keeps only the last item. Use an
  environment file for more than one variable.

### playwright

- Upload the spec and `playwright.config.ts`. A `package.json` is not
  needed when the test uses only `@playwright/test` (L, BlazeMeter run).
  `browser:` must name a project in that config.
- The engine has Playwright 1.63 and its browsers. It replaces your
  `@playwright/test` version with 1.63. Other npm packages download from the
  npm registry at run time.
- `concurrency` is the number of Playwright workers. With `hold-for` and no
  `iterations`, Taurus repeats each test up to 1000 times until the time ends.

### k6

- Make `hold-for` longer than `ramp-up`: Taurus computes the second stage as
  `hold-for - ramp-up`.
- A failed k6 run is not reported as a failure.

### ab and siege

- `ab` sends only the first request, as a GET. Its results have no response
  codes. Its average response time reads 0 in the engine image and on BlazeMeter;
  the percentiles are correct (p90 781 ms in the same run). Read the
  percentiles, not the average. (L)
- `siege` sends only the URLs; it drops methods and bodies.

## Executors to avoid on BlazeMeter

| Executor | Reason |
|---|---|
| `nunit`, `xunit` | The runner must restore NuGet packages at run time into a root-owned folder. Not proven to run. (I) |
| `tsung` | Its generated config uses plain TCP, so `https` fails. `concurrency` is new users per second. (I) |
| `external-results-loader` | Imports a results file; it makes no load. |
| `playwright-wait`, `remote-playwright` | BlazeMeter selects these itself. |
