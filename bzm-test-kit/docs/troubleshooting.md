# Troubleshooting a BlazeMeter Taurus run

Find the log first. In the run's **Logs** tab, download `bzt.log` and
`admin-artifacts.zip`. The zip holds `effective.yml` (the configuration the
engine ran), `cloud-launcher.log` and `jetpack.log`.

The engine container always ends with exit code 0. The real Taurus code is in
the last launcher line: `Taurus completed (Exit: N)`. 0 is a normal end, 1 is
an error, 3 is a failed Taurus pass/fail criterion. (M)

## Symptom, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| The run uses BlazeMeter defaults and ignores your scenario | The YAML did not parse as one document. The launcher then runs an empty config. (M) | Remove `---` separators and custom tags. Check with `python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" test.yml`. |
| `FileNotFoundError` or "script not found" | A path with a folder (`data/users.csv`) or an absolute path. Files arrive flat. | Use bare names. Use a zip to keep folders. |
| `ClientError: An error occurred (503) when calling the GetObject operation` in `s3downloader`, during prepare | The engine could not download the test files from BlazeMeter's object store (`storage.blazemeter.com`). The test itself is not the cause. (L) | Check the engine's route to `storage.blazemeter.com`: proxy, firewall, TLS inspection, and the CA bundle. Run the test again. |
| JMeter: "can't start test, check if all required plugins are available" | The JMX uses a plugin that is not in the engine, and the download failed. (M) | Remove the plugin element, or allow `jmeter-plugins.org` and `jmeter-plugins-fallback.blazemeter.com`. |
| Selenium: "Unable to obtain driver" or a driver download error | `executor: apiritif` with Selenium. The driver is not on `PATH`. (M) | Use `executor: selenium`. |
| Selenium runs Firefox, not Chrome | No `browser` key. The default is Firefox. (M) | Add `browser: Chrome`. |
| "Incorrect amount of arguments" | `waitFor...(selector)` with one argument. (M) | `waitForByCSS(selector, visible): 10s`. |
| "Could not build code" | A `wait` action. (M) | Use `waitFor...`. |
| Chrome crashes at start in a script | No `--no-sandbox`. The engine has no root. (M) | Add `--no-sandbox` and `--disable-dev-shm-usage`. |
| TestNG: `UnsupportedClassVersionError` | TestNG 7.10 needs Java 11; the engine default is Java 8. (M) | `modules.version-switch.switch-java: 11`. |
| TestNG: `NoClassDefFoundError: com/beust/jcommander/...` or `org/slf4j/LoggerFactory` | The engine has TestNG but not its `jcommander` and `slf4j-api` jars. (L) | Upload both jars and list them in `additional-classpath`. See [`examples/testng`](../examples/testng/). |
| HTTP 429 on some requests | The system under test limits the request rate. Requests with no think time reach the limit first. `blazedemo.com`, BlazeMeter's shared demo site, does this even at 1 or 2 users. (L) | Add `think-time`. Ask the owner of the system for a higher limit for the test. |
| Locust stops after 10 s | No `hold-for`. (M) | Set `hold-for`. |
| Molotov ends at once | No `hold-for`. (I) | Set `hold-for`. |
| Gatling ignores the load in the YAML | The simulation does not read the system properties. (M) | Read `concurrency`, `ramp-up`, `hold-for` with `Integer.getInteger`. |
| Gatling: "Path not exists" and a download | A Gatling version other than 3.9.5. (M) | Remove `modules.gatling.version`. |
| All requests to `google.com` or `blazemeter.com` fail | The engine maps both names to `127.0.0.1`. (L) | Test another host. |
| Pass/fail criteria in the YAML never fail the run | BlazeMeter turns off the Taurus `passfail` reporter. (L) | Set failure criteria in the BlazeMeter test. |
| A JMeter run with `iterations` ignores a load change made in the UI during the run | A plain thread group cannot change load. (M) | Use `hold-for` (a Concurrency Thread Group). |
| The test does not start on a private location | The engines the run needs do not fit the location's free slots. (I) | Lower `concurrency` or the engine count, or add agents. |
| No results in the report, but the log shows the load ran | The engine could not send results to `data.blazemeter.com`. (I) | Read `jetpack.log` in `admin-artifacts.zip`. |
| An error page counts as a success | The recording has no assertion. | Add one assertion per page. |

## Check a test before upload

1. `bzt test.yml -lint` reports unknown keys and missing scenarios.
2. Run it small on a laptop:
   `bzt test.yml -o execution.0.concurrency=1 -o execution.0.hold-for=30s`.
3. Run it in the engine image: [`../tools/engine-check.sh`](../tools/engine-check.sh).
   This finds most engine-only problems: tool versions, missing drivers, Java
   version, file layout.
