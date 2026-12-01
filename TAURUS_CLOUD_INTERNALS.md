# Taurus engine internals

What BlazeMeter's test-engine image (`blazemeter/v4`, image key
`taurus-cloud`) does, read from its own code. Use this file when a question
about the engine decides what the generator emits or what a check concludes:
the JMeter heap, CA trust inside the engine, a proxy, the hosts an engine
calls, a secret, an exit code, a file an engine writes. Read it beside
[CRANE_INTERNALS.md](CRANE_INTERNALS.md): crane creates the engine pod, and
this file says what runs inside it.

## Evidence and scope

| Item | Value |
|---|---|
| Image | `gcr.io/verdant-bulwark-278/blazemeter/v4:2.4.540-reduced`, the newest `-reduced` release on 2026-09-30 |
| Manifest digest | `sha256:99f48df11a29cad5afde5ec821b3fb9e2e9b29a7622266ed6ae9fb3519426762` |
| Config digest | `sha256:f1c821490d13152a3c2755f5a9165e066da536ffbbafa9eac46374baee9e7028` |
| Size | 3.50 GB compressed, 18 layers, one of them 2.5 GB (`COPY / /` of a prebuilt base) |
| Base | Ubuntu 24.04; `USER 1337:0`; `WORKDIR /tmp/artifacts`; empty `ENTRYPOINT`; no `CMD`, `HEALTHCHECK`, `EXPOSE` or `VOLUME` |
| BlazeMeter code | distribution `Taurus-Cloud` 1.24.541 (packages `bztcloud` 0.3.8, `bztcustom`, `pyscripts`, `python_runner`), `secrets_masker_library` 0.1.55, `bzm_common_library` 0.2.22, Jetpack 5.0.4 (`/usr/local/taurus-cloud/files/jetpack.jar`) |
| Taurus | `bzt` 1.17.1 plus later upstream commits (git `cd0fbd28`); see [Changes to Taurus](#changes-to-taurus) |
| Code read on | 2026-09-30 |
| Live run | 2026-10-01 03:20 UTC: engine `v4:2.4.533-reduced` (the version the location's image list names), crane 3.8.0, kind v1.36, JMX test, 1 VU for 60 s, engine 2 CPU / 8Gi. Capture files: pod spec, processes, environment and `/tmp/artifacts` every 3 s, the engine's stdout, crane's log |

Method: fetch the layers with the registry v2 API (anonymous pull, no
`docker pull`); list every layer; extract the Python packages, the scripts
under `/usr/local/bztcloud`, the Jetpack jar and the shared library. The
Python code is plain source, so a reference `module:line` is a real line.
Jetpack was read with `javap`. Upstream `bzt` 1.17.1 from PyPI was compared
file by file with the copy in the image. The live run then confirmed or
corrected the code reading (marks **L**). The code was read at 2.4.540 and the
live run used 2.4.533; where a fact differs by release, the text says so.

Each fact carries a mark:

- **M** (measured): read directly in the code, a file listing or the image
  config.
- **I** (inferred): reasoned from the code, from library or kernel behaviour,
  or from arithmetic. It was not observed.
- **L** (live): observed on a live cluster in this project (see `LIVE_RIG.md`).

A location can pin an older engine release (one listed `2.4.533-reduced`).
Before you rely on a fact for another release, read that release again.

Module short names: `BP` python_runner.bzm_python, `CL`
pyscripts.cloud_launcher, `U` pyscripts.utils, `EV` pyscripts.env_vars, `C`
pyscripts.consts, `CS` pyscripts.cloud_shutdown, `JP` pyscripts.jetpack, `H`
pyscripts.handlers, `LG` pyscripts.logger, `BZ` bztcloud (`__init__`), `CFG`
bztcloud/50-bztcloud.yml, `S3` bztcloud.helpers.S3, `SM`
secrets_masker.secrets_manager, `SR` secrets_masker.secrets_resolver, `BZA`
bzt.bza, `BR` bzt.modules.blazemeter.blazemeter_reporter, `JM`
bzt.modules.jmeter, `sh` /usr/local/bztcloud/cloud-launcher.sh.

## Where the engine contradicts this project

These are open. Each one needs a change in the generator, its docs or its
checks. Remove a row when the fix is merged.

| # | The engine does | This project says or does | Mark | Evidence |
|---|---|---|---|---|
| 1 | Taurus does not size the JMeter heap. BlazeMeter does: the custom config it sends has `settings.env.JVM_ARGS: -Xms3328m -Xmx6656m -XX:NewSize=64m -XX:MaxNewSize=128m -XX:MaxTenuringThreshold=2 -Dsun.rmi.dgc.*.gcInterval=600000 -Dsun.net.inetaddr.ttl=20 -Dnetworkaddress.cache.ttl=20`, and Taurus puts it in JMeter's environment. The location had no `engineXmx`. What derives 6656 is open: it is 81.25% of 8192, and `-Xms` is half of it, but only an 8Gi engine was measured. | `doctor.check_engine_heap` and `smoke` say "Taurus picks the heap itself". | L; M (no sizing code: `jmeter.sh` defaults to 1g, `memory-xmx` is the only Taurus setting) | live `taurus-custom-config.yml`; bzt.log "OS env: JVM_ARGS="; JM:316-319 |
| 2 | Runs a second JVM, Jetpack, with no `-Xmx` (`JAVA_OPTIONS` only). A JDK 11 JVM in a container takes 25% of the memory limit as its maximum heap: 2 GiB at 8Gi. With JMeter at 6656 MiB, the two heaps can reach 8704 MiB against an 8192 MiB limit. | `engine-heap` judges the JMeter heap alone. | M (no `-Xmx`); I (JVM default, sum) | JP:51-71; EV:154-156; L (jetpack PID with no `-Xmx`) |
| 3 | Calls hosts beyond `a.blazemeter.com`, `data.blazemeter.com` and `storage.blazemeter.com`, each only when a run needs it: `jmeter-plugins-fallback.blazemeter.com` and `jmeter-plugins.org` (the plugin repositories the run config names), `blazemeter.s3.amazonaws.com` (site blacklist), the npm registry (Playwright dependencies), the Jetpack download URL, and the artifact store named in the run config. | Egress checks and `SECURITY-REVIEW.md` list three fixed hosts. | L (config names the plugin repositories); M (code for the rest); I (which hosts a run gets) | [Network](#network) |
| 4 | Jetpack reads the proxy from `HTTPS_PROXY`/`HTTP_PROXY` (and lower case), but reads `NO_PROXY` only as a Java system property, which nothing sets. Jetpack ignores the `NO_PROXY` environment variable. | `proxy.no_proxy` is documented as applying to engines. | M | Jetpack `Settings.setupProxyParams`, `ProxyRoutePlanner` |
| 5 | With secrets in the test, starts a Flask server on `0.0.0.0:5555`. Any pod that reaches the engine pod's IP can call it. | `SECURITY-REVIEW.md` names no listening port on an engine. | M (bind); I (reach) | SM:456-457 |
| 6 | JMeter's BeanShell server listens on **ports 9000 and 9001 on every interface** (IPv6 any address) for the whole run, on a plain JMX test. The BeanShell telnet port runs any script it receives, with no login. Any pod that reaches the engine pod's IP can run code as the engine user, which holds the session token and the object-store credentials. | `SECURITY-REVIEW.md` names no listening port on an engine; a NetworkPolicy is not generated. | L (`/proc/net/tcp6` in a running engine); M (`beanshell.server.port=9000` in `jmeter-bzt.properties`, set by `cloud-utils`) | BZ:357-376 |

## How a test runs

```
crane: runContainer (name, command, args and environment from BlazeMeter)
 └ Kubernetes Job (restartPolicy Never), one pod, container uid 1337, gid 0
    command: /usr/local/bztcloud/cloud-launcher.sh
    args:    <original-config URL> <custom-config URL>          (a third URL, secrets, only with secrets)
    └ cloud-launcher.sh  (bash -x, PID 1)
       └ usr-local-bztcloud-cloud-launcher  (python_runner.bzm_python:main)
          ├ secrets proxy (mitmproxy, 127.0.0.1:4444) and Flask (0.0.0.0:5555)   only with secrets
          ├ CloudLauncher: CA import, config download, config edits
          └ python -m bzt taurus-custom-config.yml taurus-original-config.yml final-overrides.yml
             ├ services: cloud-utils, atop, Jetpack download, Jetpack (java -jar), uploaders, time limit, ...
             ├ executor: JMeter | Gatling | Locust | Apiritif/Selenium | Playwright | Newman | ...
             └ reporters: ldjson export (read by Jetpack), BlazeMeter reporter (engine metrics only, see Results path)
          └ CloudShutdown: zip, upload, "Taurus completed (Exit: N)", status image-done, exit 0
```

**Start-up command (L).** The pod spec of a live engine has
`command: ["/usr/local/bztcloud/cloud-launcher.sh"]` and two `args`:
`https://a.blazemeter.com/api/v4/taurus/<session>/original-config` and
`.../custom-config`. The session is the pod name without its suffix (for
example `r-v4-<24 hex>`). There is no start-up script: `STARTUP_SCRIPT_URL` was
not set, so the image's own `cloud-launcher.sh` is the entry point.
`cloud-launcher.sh` does not call `request_ca_bundles.sh` (M); the Python
launcher imports a CA bundle itself when `REQUESTS_CA_BUNDLE` is set (M, see
[CA trust](#ca-trust); this run set none). The master state `INIT_SCRIPT` therefore covers the
launcher and Taurus start-up, not a downloaded script.

Measured timeline of a 60 s JMX test on one engine (UTC, L):

| Time | Event |
|---|---|
| 03:20:27 | crane starts the Job (`Starting container`) |
| 03:20:30 | launcher reads its config (session id already set: BlazeMeter put `SESSION_TOKEN` in the env) |
| 03:20:36 | `Taurus update complete` (no install URL set, so nothing ran) |
| 03:20:41 | `bzt` starts; configs loaded |
| 03:20:43 to :49 | shellexec: atop, Jetpack download check (`Downloading skipped (No URL)`), Jetpack start, `unzip` of any zip |
| 03:20:52 to :54 | Jetpack 5.0.4 JVM up, watching `/tmp/artifacts`; `Not using proxy. Did not find any proxy environment variables` |
| 03:20:57 | Taurus engine starts; metrics sent to `https://a.blazemeter.com/hs` |
| 03:20:58 | `Got start command`, `Allowed to proceed with start`; BeanShell port 9000; happysocks connected; JMeter starts |
| 03:21:10 | first `exported.jetlag.ldjson` data |
| 03:22:04 | load ends (60 s hold) |
| 03:22:28 to :33 | `CloudShutdown`: admin zip, artifacts zip, uploads |
| 03:22:36 | `Taurus completed (Exit: 0)` |
| 03:22:37 | crane `Terminating container` and deletes the Job: BlazeMeter's remove command arrives one second after the engine's last log line |

The engine used 2 min 9 s for a 60 s hold; about 30 s of that is before JMeter
starts and about 30 s after the load ends.

### Launcher, in order (M unless marked)

1. `cloud-launcher.sh`: sources `/etc/profile.d/bzt_playwright.sh` and
   `env_vars.sh`; exits 0 for the argument `image-builder`. **As UID 0 it runs
   `chown -R root:root /shared`** (about 25 000 files). `sh`:1-26
2. `bzm_python.main` → `prepare_secrets()`: reads the three URLs from argv. With
   no `SESSION_TOKEN` and `PROVIDER=ec2`, it reads the EC2 instance id from
   `169.254.169.254` and posts to `GET_SESSION_URL` for a session; any other
   provider without a token exits 0. A Kubernetes engine gets
   `SESSION_TOKEN` and `PROVIDER=harbor` in its env, so this step logs
   `Session id is set` and goes on. U:101-160; L
3. With a secrets URL: fetches the secret values (below). An error reports
   `ERROR_SESSION_SECRETS_TAURUS` and shuts down without a run. CL:164-179
4. `CloudLauncher._prepare`: creates `/tmp/artifacts`, `/tmp/artifacts/admin`
   and `/usr/local/taurus-cloud/files`; copies `final-overrides.yml`; sets
   `LD_PRELOAD=libhostspriv.so`. CL:30-65
5. `CloudLauncher._run` (CL:94-133):
   - `REQUESTS_CA_BUNDLE` set → [CA import](#ca-trust).
   - `update_taurus()`: `pip install` each of `TAURUS_CLOUD_URL`,
     `TAURUS_BZT_URL`, `APIRITIF_URL` that is set. With none set it does
     nothing. A set value is a run-time install from the network.
   - Linux and `BLACKLIST_SITES` true → appends
     `https://blazemeter.s3.amazonaws.com/install/dependencies/blazemeter.blacklist.v4.txt`
     to `/tmp/artifacts/hosts_override`. U:163-180
   - Downloads the original config (`POST` with `{"token": SESSION_TOKEN}` and
     headers `X-TEST-FILE-NAME`, `X-TEST-SCRIPT-TYPE`), **removes its
     `execution` block**, and saves `taurus-original-config.yml`. HTTP 410 means
     "session already ended": shutdown without upload. U:318-374
   - Downloads the custom config (`taurus-custom-config.yml`); strips the
     `!bzm_aws_s3` YAML tag; injects secrets. U:213-239
   - `VERIFY_SSL` false → writes `settings.proxy.ssl-cert: false`.
     `CONCURRENCY_CONTROL_ENABLED` true → `modules.jmx-rampup.enabled: true`.
     U:183-210
   - `included-configs` in either file → downloads their files from S3 with the
     `s3downloader` service parameters and removes `execution` from each. U:272-315
   - UID 0 on Linux → `iptables` REJECT of TCP 80 and 443 to
     `169.254.169.254`. Without `NET_ADMIN` the call fails and the run goes on
     (I: `Popen`, result not checked). CL:68-78
   - Runs `python -m bzt <custom> <original> <final-overrides>`, waits, then
     `CloudShutdown(return_code)`. CL:80-92, 131-133

Signals: `SIGINT` or `SIGTERM` to the launcher kills every `java`,
`chromedriver` and `geckodriver` process and runs `CloudShutdown`. H:45-62.
A Taurus `shellexec` post-process does the same kill. CFG

### Taurus configuration the image adds

Taurus merged these files in this order (L, `bzt.log`; each package's
`bzt-configs.json` names its own):

1. `bzt/resources/10-base-config.yml`
2. `bztcustom/30-custom.yml`
3. `bztcloud/50-bztcloud.yml`
4. `/etc/bzt.d/50-jmeter-plugins-all.yml`, `90-artifacts-dir.json`,
   `99-zinstallID.json`
5. the command line: `/shared/.bzt-rc` (Taurus's sample file, all comments),
   `/tmp/artifacts/taurus-custom-config.yml`,
   `/tmp/artifacts/taurus-original-config.yml`,
   `/usr/local/bztcloud/final-overrides.yml`

The custom config therefore overrides the image, and `final-overrides.yml` has
the last word. The original config is empty for a JMX test (BlazeMeter's
`execution` block is removed from it, and the custom config carries
`execution`).

`50-bztcloud.yml` (M):

| Key | Value |
|---|---|
| `services` | `forced-headers`, `virtual-display`, `cloud-utils`, `periodic-uploader`, `initial-uploader`, `version-switch`, `secrets-folders-cleaner`, `timelimit`, `jmx-rampup`, `shellexec` |
| `shellexec.prepare` | `atop -a -w admin/atop.binlog 15` (background); Jetpack download; Jetpack run (background) |
| `shellexec.post-process` | kill `java`, `chromedriver`, `geckodriver` |
| `reporting` | `ldjson-results` → `/tmp/artifacts/exported.jetlag.ldjson` |
| `cloud-utils.hosts` | `127.0.0.1 google.com`, `127.0.0.1 blazemeter.com` (into `hosts_override`) |
| `cloud-utils.start-allow-limit` | 300 s here; the live custom config overrides it to 1 ms; `start-limit-exceeded-shutdown: false` |
| `periodic-uploader` | disabled here; the live custom config enables it. It uploads `bzt.log`, `jmeter.log`, `error.jtl`, the Playwright JSONL every 60 s, plus 300-line tails |
| `consolidator` | `generalize-labels: 500`, `max-error-variety: 100`, ignore labels `_#ignore*` |
| `console` | disabled; `settings.check-updates: false` |

`final-overrides.yml` (M): `provisioning: local`; services `final-notifier`
and `dynjmx`.

**What BlazeMeter's custom config held for a JMX test (L).** The launcher
saved it as `/tmp/artifacts/taurus-custom-config.yml`. Credentials are left out
here.

| Key | Value |
|---|---|
| `execution` | one JMeter execution: `concurrency`, `hold-for: 60s`, `ramp-up`, `locations`, `scriptHash` |
| `modules.jmeter` | `version: '5.5'` (`version-type: stable`); properties `jpgc.repo.address: https://jmeter-plugins-fallback.blazemeter.com/jmeter-plugins.json;https://jmeter-plugins.org/repo/`, `jpgc.repo.sendstats: false` |
| `settings.env.JVM_ARGS` | `-Xms3328m -Xmx6656m -XX:NewSize=64m -XX:MaxNewSize=128m -XX:MaxTenuringThreshold=2` and four `-D` options (the heap source) |
| `settings.env` | `TAURUS_JMETER_DISABLE_AUTO_DETECT: true` (turns off JMeter version auto-detect, JM:239), `TAURUS_EXECUTIONS_INDEX/TOTAL`, `TAURUS_LOCATIONS_INDEX/TOTAL`, `TAURUS_SESSIONS_INDEX/TOTAL` |
| `modules.cloud-utils` | `aws-params` (bucket `blazemeter-gcp`, `endpoint_url: https://storage.blazemeter.com`, `use_path_style_endpoint: true`, region `us-east-1`, a key id, secret and token, `data-path-array: masters/<master>/tests/<test>, masters/<master>/folders, masters/<master>/files/common`, `report-path`, `url: s3://…/masters/<master>/sessions/<session>/`); `commands-channel.url: https://a.blazemeter.com/api/v4/taurus/{session_id}/poll`; `status-notify-url: …/<session>/notify`; `report-messages-url: …/<session>/report-messages`; `delayed-start: false`; `start-allow-limit: 1ms`; `sleep-after: 0`; `session`, `session-token` |
| `modules.cloud-utils.jetpack-config` | `acceleratedStart`, `compress`, `maxLabels: 300`, `maxDataBufferSeconds: 5`, `maxLabelsBufferSeconds: 2`, `submitUrl: https://data.blazemeter.com/submit.php`, `downloadUrl: ''`, `metadata` (locationId, masterId, scenarioId, sessionCount, sessionId, sessionToken, testId, userId, `includeTransactions`, `finishedFileData`, `finishedFileLabels`) |
| `modules.blazemeter` | `address: https://a.blazemeter.com`, `data-address: https://data.blazemeter.com`, `happysocks-address: https://a.blazemeter.com/hs`, `happysocks-use-clickhouse`, `send-concurrency-metric`, `send-monitoring: false` |
| `reporting` | `blazemeter` with **`send-data: false`** and `upload-artifacts: false`; `ldjson-results` → `exported.jetlag.ldjson` with `finished-files` |
| `modules.consolidator` | `extend-aggregation: true`, `generalize-labels: 1500`, `collect-error-response-bodies`, `error-response-bodies-limit: 10` (10240 bytes each) |
| `modules.periodic-uploader`, `modules.initial-uploader` | both `enabled: true`; upload every 60 s |
| `services` | `s3downloader` (test files, shared folders and common files from the bucket), a `shellexec` that runs `unzip -o` on each `*.zip`, and `timelimit` with `default-limit: 10080m` and `graceful-shutdown-delay: 604740s` |

`50-jmeter-plugins-all.yml` (M): plugins `jpgc-casutg`, `-dummy`, `-ffw`,
`-fifo`, `-functions`, `-json`, `-perfmon`, `-prmctl`, `-tst`, `-webdriver`,
`-wsc`, `bzm-siebel`, `-hls`, `-http2`, `-rte`, `bzm-jmeter-citrix-plugin`.
Only the first nine `jpgc` plugins are in `lib/ext`. See [Network](#network).

### Run phases and BlazeMeter's master states

The `cloud-utils` service posts `{"status": …, "token": …}` to
`status-notify-url` and long-polls `commands-channel.url` for commands. M
(BZ:95-110, 290-341, 476-536)

| Engine step | Status posted | Master state (I) |
|---|---|---|
| crane creates the pod | — | `BOOT_STARTING` |
| launcher, config download | — | `INIT_SCRIPT` |
| Taurus `prepare` (tools, plugin detection) | `preparing` | `INIT_SCRIPT` |
| Taurus `startup`; JMeter BeanShell ports set | `starting`, then `ready` | `TAURUS_ENGINE_READY` |
| wait for the `start` command | — | — |
| load runs; KPI posted | — | `DATA_RECEIVED` |
| stop, or the duration ends | `shutting down`, `post-processing`, `bzt-done` | `TERMINATING`, `PROCESSING FINAL DATA POINTS` |
| `CloudShutdown` finishes | `image-done` | `ENDED` |

The master states are from live runs (L); their match to engine steps is
inferred. Jetpack posts the KPI data, not the Taurus reporter.

**Start gate (M, BZ:141-176).** After `ready`, the engine waits for a `start`
command. With `delayed-start`, it first waits for a `ready` command (all
sessions ready) or `start`. After `start-allow-limit` without `start`, it
starts anyway, because `start-limit-exceeded-shutdown` is false. The image
default is 300 s. BlazeMeter's custom config set `start-allow-limit: 1ms` and
`delayed-start: false`, and `Got start command` came within 1 s of the engine
starting (L). With a limit of 1 ms, the gate does not hold an engine for the
others, so each engine of a multi-engine run starts on its own. I

**Commands (M, BZ:201-259):** `start`; `stop` (manual shutdown: upload, stop
executors); `concurrency_change` (sent to Taurus's `jmx-rampup` listener on
`localhost:6000`, authkey `blazemeter` unless the service sets one);
`beanshell` (a script to each JMeter's BeanShell telnet port, 9000 and up);
`ping`; `ready`.

**Stop from the UI (M, BZA:784-789).** Each KPI post returns the session
status. A `statusCode` above 100 raises `ManualShutdown` ("The test was
interrupted through Web UI").

**Time limit (M, timelimiter:17-38).** The run ends at the longest declared
executor duration + 10 s + `graceful-shutdown-delay`. The image default for
the delay is 5 min; BlazeMeter's custom config set 604740 s (about 7 days) and
`default-limit: 10080m`, so the engine's own limit is a 7-day backstop and the
test's duration and BlazeMeter's stop command end the run (L).

**Dynamic load (M, dynjmx).** In each JMX, the Concurrency Thread Group's
target, ramp-up and steps, and a throughput shaper's borders, become
`${__P(BM_CTG_TargetLevel,…)}`, `${__P(BM_CTG_RampUp,…)}`,
`${__P(BM_CTG_Steps,…)}` and `${__P(blazemeter.throughput,…)}`. BlazeMeter
changes load during a run through these properties.

**Data split (M, BZ:717-757).** With `split-files.enabled`, each CSV (or the
listed files) keeps only the lines where `line % num-engines == engine-index`;
the full file is kept as `<file>.full`.

### Shutdown and exit code (M, CS:26-117)

1. A lock file `/tmp/artifacts/cloud-shutdown.lock` makes shutdown run once.
2. Credentials for the artifact store come from `modules.cloud-utils.aws-params`
   in the custom config.
3. `admin-artifacts.zip`: `cloud-launcher.log`, `effective.yml/json`,
   `merged.yml/json`, the config files, `jetpack.log`, `jetpack.properties`,
   `atop.log` and others (`C`:49-53).
4. `artifacts.zip`: everything else under `/tmp/artifacts`, except `admin`,
   `keys.d`, `node_modules`, `keys*` and zips. Both zips, their listings and
   `bzt.log` (with a 100-line tail) go to the artifact store.
5. Sleeps `sleep-after` (5 s by default; the live config set 0), logs
   **`Taurus completed (Exit: N)`**, posts `image-done`.
6. **Exits 0 unless `VERBOSE` is set.** The container, Job or pod therefore
   ends `Succeeded` even when Taurus failed. The event text is the only place
   the real code appears; `livetest.taurus_exit_codes` reads it. M; L
   (memory-starved engines ended `ENDED` with exit 1 in the event; the live
   run printed `Taurus completed (Exit: 0)` and `SystemExit: 0`)

BlazeMeter's remove command deleted the Job one second after the last log
line (L, crane log: `Terminating container` at 03:22:37, engine log at
03:22:36). The pod is gone almost at once, so read engine evidence while the
run is live; the rig's heap and exit-code checks depend on it.

## Results path

| Data | Producer | Path to BlazeMeter | Mark |
|---|---|---|---|
| KPI per second (load), Taurus path | Taurus BlazeMeter reporter | `POST {data-address}/submit.php?session_id&signature&test_id&user_id&target`. **Off in a live JMX run**: the custom config set `send-data: false`, and `bzt.log` has no `submit.php` call | M (BZA:761-789); L (off) |
| KPI per second (load), Jetpack path | `ldjson-results` → Jetpack | Jetpack watches `/tmp/artifacts` for Taurus-exported `.ldjson`, builds HdrHistogram datapoints, `POST`s to `submitUrl` (`https://data.blazemeter.com/submit.php`) with headers `X-BZM-SESSION`, `X-BZM-SESSION-TOKEN`. **This carried the run's results**: 10 `Successful submit with response: {"success":true}` lines in `jetpack.log` for a 60 s run, the first at 03:21:13 | M (Jetpack classes); L |
| Engine metrics, concurrency | Taurus BlazeMeter reporter | `happysocks-address` (`https://a.blazemeter.com/hs`, socket.io at `/hs/api-ws`); the live run logged `Connected to happysocks server (0.35s)` | M (BR:158-175); L |
| Functional results (Selenium, Apiritif) | `func-sender` | `POST` to `data-service-address`; files to the artifact store | M (functional:62-176) |
| Artifacts, logs | `CloudShutdown`, uploaders | S3-compatible store from `aws-params` (boto3) | M |
| Single files | Taurus `upload_file` | `POST {data-address}/api/v4/image/<session>/files?signature` | M (BZA:792-817) |
| Log lines | `pyscripts.logger` | `POST EVENTS_URL` with `{message, token, level}`; INFO and above | M (LG:86-117) |

The custom config chooses the KPI path. For a JMX test it used Jetpack and
turned the Taurus reporter's data off (L). Jetpack runs only when the config
gives `cloud-utils.jetpack-config`; without `jetpack.properties` it exits 0.
M (BZ:437-464; JP:43-48). If Jetpack fails to start or to reach
`data.blazemeter.com`, the engine runs the whole test and BlazeMeter shows no
data; `jetpack.log` and `jetpack-download.log` are in `admin-artifacts.zip`.
I (from `JP:59-61`, which logs "Test is running, but will not upload data!")

## Executors and tools in the image (M)

The full list, with every executor's keys, versions and limits, is in
[TAURUS_BZT_INTERNALS.md](TAURUS_BZT_INTERNALS.md#which-executor-to-use).
Summary:

| Tool | Version | Where |
|---|---|---|
| JMeter | 5.5 (default) and 5.6.3 | `/shared/.bzt/jmeter-taurus/<v>` |
| Gatling | 3.9.5 | `/shared/.bzt/gatling-taurus/3.9.5` |
| Locust, Molotov, Apiritif, pytest, Robot Framework | 2.46.6, 2.6, 1.1.3, 9.1.1, 7.5 | Python packages |
| Selenium (Python) | 4.49.0 | `/shared/.bzt/python-packages/3.12.3` |
| Chrome + chromedriver; Firefox + geckodriver | 154.0.8037.57 + 154.0.8037.57; 156.0 + 0.37.1 | `/opt/google/chrome`, `/usr/lib/firefox`, `selenium-taurus/tools/drivers` |
| JUnit 4.13.2 and 5.10.3, TestNG 7.10.2, taurus-java-helpers 1.27 (no Selenium jars) | — | `/shared/.bzt/selenium-taurus` |
| Mocha, selenium-webdriver (JS) | 11.7.5, 4.23.0 | `/shared/.bzt/selenium-taurus/mocha` |
| Playwright | 1.63.0; Chromium 153, Firefox 155, WebKit 26.6 | `/shared/.bzt/playwright`, `/opt/playwright/browsers` |
| Newman | 6.2.2 | `/shared/.bzt/newman` |
| k6, ab, siege, tsung | 2.3.0, 2.3, 4.0.7, 1.7.0 | `/usr/bin` |
| Java | 8 (default `java`), 11, 17, 21, 25; `javac` is JDK 25 | `/usr/lib/jvm` |
| Python | 3.12.3 (system) | packages in `/usr/local/lib/python3.12/dist-packages` and `/shared/.bzt/python-packages/3.12.3` |
| Others | Node 20.20.2, Ruby 3.4.11, .NET SDK 8.0.423, Erlang 25.3, Xvfb, atop, trickle, mitmproxy 12.2.3 | — |

- `version-switch` runs `update-java-alternatives --set java-1.<v>.0-openjdk-amd64`
  for `switch-java`. `/etc/alternatives` and `/var/lib/dpkg/alternatives` are
  mode 777, and the image patches the script's root check to
  `[ "0" -ne 0 ]`, so a non-root engine can switch. An error on Linux stops
  the run. M (BZ:597-611; layer listing; `update-java-alternatives`:148)
- Network emulation (`net-emulator`): as UID 0, `shaper.sh` builds a network
  namespace with `ip`, `iptables` and `tc` netem, and every executor runs under
  `ip netns exec ebox`. Without `NET_ADMIN` these commands fail, but the
  wrapper is still applied, so the executor fails (I). As another UID it uses
  `trickle` in user space. M (net_emulator:10-57, 77-143)
- Playwright BBT (`playwright-wait`): the engine asks BlazeMeter to start a
  browser elsewhere: `POST <base>/api/v4/taurus/<session>/spawn-playwright-charmander`.
  BlazeMeter sends a `runContainer` to an agent of a GUI Functional location,
  and the engine polls object storage every 10 s for the result JSONL. So a
  Playwright BBT run needs a GUI Functional location too. M (code); I
  (location)
- `capturehar` is a stub in the reduced image. `limiter` caps concurrency
  100, 50 RPS and 5 min (limited server mode). M

## Changes to Taurus

The `bzt` wheel in the image is not the PyPI 1.17.1 wheel (different hash).
It is upstream code after 1.17.1 (git `cd0fbd28`, build of 2026-09-24). M

| File | Change |
|---|---|
| `modules/javascript.py` | Playwright packages link to a frozen store in `~/.bzt/playwright`; `npm install` runs `--offline`, then `--prefer-offline`. A Playwright test with no customer dependencies needs no registry. |
| `modules/_remote_playwright.py` | new executor `remote-playwright` |
| `modules/eft.py`, `blazemeter_reporter.py` | `failed_transactions.json` in the artifacts, only with `generate-failed-transactions` |
| `modules/aggregator.py` | extended aggregation reaches nested readers |
| `modules/services.py` | Xvfb starts with `use_xauth=True` |

## Configuration

**Environment BlazeMeter put on a live engine pod (L).** Crane copies the
`runContainer` environment into the Job unchanged and adds `AUTH_TOKEN`
(CRANE_INTERNALS). With no proxy, CA or `extra_env` configured, the pod had
exactly these variables, and no `STARTUP_SCRIPT_URL`:

| Variable | Value |
|---|---|
| `SESSION_ID` | `r-v4-<24 hex>`, the pod name without its suffix |
| `SESSION_TOKEN` | a signed token of 224 characters |
| `MASTER_ID`, `TEST_ID`, `PROJECT_ID` | ids of the run; `TEST_COLLECTION_ID` empty |
| `DOCKER_SERVER_ID` | the agent's ship id |
| `LAUNCH_INDEX` | `0` |
| `PROVIDER` | `harbor` |
| `SCRIPT_TYPE`, `FILE_NAME` | `jmeter`, `bzm-opl-gen-smoke.jmx` |
| `EVENTS_URL` | `https://data.blazemeter.com/api/v4/taurus/<session>/events` |
| `REFRESH_S3_URL`, `S3_CRED_INTERVAL` | `https://a.blazemeter.com/api/v4/credentials/s3-creds`, `0` (no refresh) |
| `NETWORK_CHECKING_URL`, `NETWORK_CHECKING_TIMEOUT` | `https://data.blazemeter.com`, `120` |
| `BLACKLIST_SITES`, `CONCURRENCY_CONTROL_ENABLED` | `0`, `0` |
| `EXTRA_CURL_ARGS` | base64 of `--retry 5` |
| `PYTHONWARNINGS`, `LC_ALL`, `TAURUS_BZTREMOTE_URL` | `ignore:Unverified HTTPS request`, `en_US.UTF-8`, empty |
| `AUTH_TOKEN` | crane's token, 64 characters |

The pod had no `ports`, no volume except the service account token, the
`default` service account, `terminationGracePeriodSeconds: 30`, and requests
equal to limits (QoS `Guaranteed`). The probes and `preStop` hook are crane's
`if [ -f /healthcheck.sh ]` fallbacks. The container's `securityContext` was
`runAsUser: 1337`, `runAsGroup: 0`, `allowPrivilegeEscalation: false`, all
capabilities dropped, `privileged: false`.

Environment variables the image's code reads (M). Most are set by BlazeMeter's
`runContainer` environment, not by crane.

| Variable | Effect |
|---|---|
| `SESSION_TOKEN`, `SESSION_ID` | session identity for every BlazeMeter call |
| `EVENTS_URL` | log lines to BlazeMeter |
| `FILE_NAME`, `SCRIPT_TYPE` | headers on the original-config download |
| `PROVIDER`, `GET_SESSION_URL`, `BATCH_TOKEN`, `BATCH_ID`, `INSTANCE_ID` | session lookup for cloud (EC2) engines only |
| `TEST_ID`, `MASTER_ID`, `USER_ID`, `NETWORK_CHECKING_URL` | functional reporting and Playwright BBT |
| `REFRESH_S3_URL`, `S3_CRED_INTERVAL`, `API_KEY_ID`, `API_KEY_SECRET` | object-store credential refresh |
| `TAURUS_SECRETS_VALUES_URI` | set by the launcher from argv 3 |
| `REQUESTS_CA_BUNDLE` | [CA trust](#ca-trust) |
| `VERIFY_SSL` | false (`0`, `f`, `false`, `n`, `no`, `off`): no TLS verification for the launcher, uploads, Jetpack, Taurus |
| `HTTP_PROXY`, `HTTPS_PROXY`, `NO_PROXY` (and lower case) | proxy for Python clients; Jetpack: [row 4](#where-the-engine-contradicts-this-project) |
| `BLACKLIST_SITES` | default false; true downloads the blacklist |
| `CONCURRENCY_CONTROL_ENABLED` | default false; true enables `jmx-rampup` |
| `TAURUS_CLOUD_URL`, `TAURUS_BZT_URL`, `APIRITIF_URL` | `pip install` at start |
| `JETPACK_JAVA_PATH`, `JETPACK_JAR_FILENAME`, `JETPACK_DOWNLOAD_URL`, `JETPACK_PROPERTIES_FILE`, `JAVA_OPTIONS` | Jetpack; Java defaults to `/usr/lib/jvm/java-11-openjdk-amd64/bin/java` |
| `LOG_LEVEL`, `VERBOSITY_LEVEL`, `VERBOSE` | logging; `VERBOSE` also keeps the real exit code |
| `ARTIFACTS_DIR`, `PYMAGE_WORKDIR`, `TAURUS_CLOUD_PATH` | paths (`/tmp/artifacts`) |
| `PLAYWRIGHT_BROWSERS_PATH`, `PLAYWRIGHT_*_FORCED_VERSION` | Playwright, from `/etc/profile.d` |

`AUTH_TOKEN`, which crane puts in every engine, is read by no code path of the
engine. Only `bzm_common_library`'s `CraneHttpRefresh` reads it, and the engine
never uses that class. M (absence)

## CA trust

With `REQUESTS_CA_BUNDLE` set (M, U:33-69):

- Each certificate in the file is imported with `keytool` into
  `/etc/ssl/certs/java/cacerts` (password `changeit`). Every JDK in the image
  links its `cacerts` to that file, and the file is mode 0666, so the import
  works as UID 1337. JMeter and Jetpack then trust the bundle.
- `SSL_CERT_FILE` = the bundle. `NODE_EXTRA_CA_CERTS` = the bundle unless
  already set (it adds to Node's trust; it does not replace it).
- Python `requests` and boto3 use the bundle as their **only** trust store
  (`S3`:64-67). A bundle that holds only the corporate CA breaks a direct TLS
  connection to a public host. This matches `docs/ca-trust.md`: give the full
  bundle. I
- A read-only root filesystem stops the `keytool` import, so the JVMs do not
  trust the corporate CA. I

Exceptions: the secret-values calls always use `verify=False` (SR:228, 362).
Their payload is encrypted to a one-time RSA key (below).

## Network

Hosts an engine connects to (M from code unless marked):

| Host | When |
|---|---|
| `a.blazemeter.com` | every run: config download, command poll (`/api/v4/taurus/<session>/poll`), status (`/notify`), error messages, happysocks (`/hs`); L |
| `data.blazemeter.com` | log lines (`EVENTS_URL`), Jetpack KPI (`/submit.php`), the network check; L in the proxy log |
| `storage.blazemeter.com`, the `endpoint_url` in `aws-params` (bucket `blazemeter-gcp`, path-style) | test files in, artifacts out; L in the proxy log |
| the Jetpack `downloadUrl` | when the config sets it; empty in the live run |
| `blazemeter.s3.amazonaws.com` | `BLACKLIST_SITES` true |
| `jmeter-plugins-fallback.blazemeter.com` and `jmeter-plugins.org` | the run config names both as `jpgc.repo.address` (L). A script that needs a plugin not in `lib/ext` triggers `PluginsManagerCMD install-for-jmx` (`detect-plugins` defaults to true, JM:287-289, 1610-1629). The live JMX run needed no plugin and `bzt.log` has no plugin-manager line (L). Air-gapped, a missing plugin makes JMeter fail with "check if all required plugins are available" (BZ:184-190). I |
| `registry.npmjs.org` | Playwright tests that declare their own dependencies |
| the `pip` URLs | `TAURUS_CLOUD_URL`, `TAURUS_BZT_URL`, `APIRITIF_URL` set |
| the system under test | always; JMeter ignores `HTTP(S)_PROXY` for samplers (L, `docs/live-test.md`) |

**DNS override.** `LD_PRELOAD=libhostspriv.so` (setuid root, in `/usr/lib`)
wraps `getaddrinfo`, `gethostbyname*` and `inet_aton` and reads
`/tmp/artifacts/hosts_override`. Test-level `hosts`, the blacklist and the
image's two default lines go there. M. In the live run the file held exactly
those two lines, `127.0.0.1 google.com` and `127.0.0.1 blazemeter.com`, with
`BLACKLIST_SITES=0`, so **an engine cannot sample `google.com` or
`blazemeter.com`**: both resolve to 127.0.0.1 (L, file; I, effect). Its own
calls to `a.blazemeter.com` and `data.blazemeter.com` worked, so the match is
on the whole name (I). The match rule was not disassembled.

**Instance metadata.** Only as UID 0 with `NET_ADMIN` does the engine block
`169.254.169.254`. Under `restrict_engines` the engine can reach the node's
metadata service if the network allows it. I

## Secrets

When the test uses BlazeMeter secrets (M, CL:164-179; SR; SM):

1. The launcher makes a one-time RSA-2048 key pair and posts the public key and
   `SESSION_TOKEN` to the secrets URL. It receives AES-CBC data with an
   RSA-OAEP-encrypted key, or a `request_id` to poll for up to 90 s (vault
   integrations). Keys come back prefixed `BZM_SECRET_`.
2. Secrets are injected: into `modules.jmeter.properties` when every executor
   is JMeter; into `settings.env` when none is; into both otherwise. For a
   Selenium original config, `${__P(key)}` strings are replaced in place.
   U:242-269, 377-392
3. A mitmproxy on `127.0.0.1:4444` becomes `HTTP(S)_PROXY` for the launcher and
   its helpers. It replaces every secret value in a request body with
   `*************************`, and refuses a `POST`/`PUT`/`PATCH` to object
   storage without the header `bzm-file-cleaned: true`. The customer's proxy
   becomes its upstream; `blazemeter.com` and `blazemeter.net` are removed from
   `NO_PROXY` so their traffic passes the mask. SM:46-123, 263-308
4. `bzt` itself runs with the original proxy settings restored. CL:80-92
5. Every 10 s a helper rewrites files under `/tmp/artifacts` to mask secret
   values; `.jtl`, `.ldjson` and `simulation.log` are masked into copies.
   Uploads are blocked when masking fails.
6. A Flask server on **`0.0.0.0:5555`** serves `/secrets-clean-file`,
   `/secrets-mask-body` and `/secrets-resolver`.

Where values appear (I): the custom config (`/tmp/artifacts/taurus-custom-config.yml`),
the JMeter properties file and the process environment, for the whole run.

## Security posture of the image (M unless marked)

- Built for rootless use: `ROOTLESS_UID=1337`, GID 0. `/shared` (HOME, tools,
  `.mitmproxy`) is owned by 1337 with group = user permissions. `/tmp/artifacts`,
  `/usr/local/taurus-cloud`, `/usr/local/bztcloud`, `/etc/alternatives` and
  `/var/lib/dpkg/alternatives` are mode 777; `cacerts` is 0666.
- An engine writes `/tmp/artifacts`, `/tmp`, `/shared`, `cacerts` and the Java
  alternatives during a run. A read-only root filesystem breaks the run unless
  each is a writable volume. I
- Setuid files: `Xvfb`, `chrome-sandbox`, `libhostspriv.so`, and Ubuntu's
  `su`, `passwd`, `pkexec`, `mount`, `umount`, `chfn`, `chsh`, `gpasswd`,
  `newgrp`. With `allowPrivilegeEscalation: false` (crane sets it for a
  non-zero UID) they cannot gain privilege. I
- No `/healthcheck.sh` and no `/pre-stop-hook.sh` exist in the image. Crane's
  probes and preStop hook therefore take their fallback branch on every engine.
- Listening ports (L): **9000 and 9001 on every interface** (JMeter's
  BeanShell server and its telnet port, from `beanshell.server.port=9000` in
  `jmeter-bzt.properties`; see [contradiction 6](#where-the-engine-contradicts-this-project)).
  Nothing else listened in the live run. By code (M): `jmx-rampup` 6000
  (`localhost`, only during a `concurrency_change`), and with secrets 4444
  (`127.0.0.1`) and 5555 (all interfaces).
- Processes in a live run (L): `bash -x cloud-launcher.sh` as PID 1, the
  Python launcher, `bzt`, the S3 uploader, atop, the Jetpack launcher and JVM
  (`/usr/lib/jvm/java-11-openjdk-amd64/bin/java`), `Xvfb`, and JMeter
  (`/usr/bin/java`, which the image's alternatives point to Java 8). At
  steady state the 8Gi pod used 1.39 GB; JMeter's resident set was 365 MB and
  Jetpack's 233 MB. Zombie `[python] <defunct>` entries stay until the pod
  ends. The engine has no `ps` restriction: `kubectl exec` works.
- Python helpers write the artifact-store credentials to a temporary YAML file
  that is not deleted (`delete=False`). BZ:796-797

## Logs and files

| File | Content |
|---|---|
| `/tmp/artifacts/bzt.log` | Taurus log; uploaded at the end and as a tail |
| `/tmp/artifacts/cloud-launcher.log` | launcher log (stdout too); in `admin-artifacts.zip` |
| `/tmp/artifacts/jmeter.log`, `error.jtl`, `kpi.jtl` | JMeter |
| `/tmp/artifacts/exported.jetlag.ldjson` | aggregated datapoints for Jetpack |
| `/tmp/artifacts/admin/atop.binlog`, `atop.log` | host activity every 15 s |
| `/tmp/artifacts/jetpack.log`, `jetpack.properties`, `jetpack-download.log` | Jetpack; `jetpack.properties` holds the session token |
| `/tmp/artifacts/hosts_override` | DNS overrides |
| `/tmp/artifacts/taurus-custom-config.yml`, `taurus-original-config.yml` | the downloaded configs; the custom one holds the object-store credentials and the session token |
| `/tmp/artifacts/effective.yml`, `merged.yml` (and `.json`) | Taurus's merged configuration |
| `/tmp/artifacts/modified_<script>.jmx`, `jmeter-bzt.properties`, `jmeter.out`, `jmeter.err` | what JMeter was given and wrote |
| `/tmp/artifacts/secrets_encoded_error.jtl(.zip)` | a masked copy of `error.jtl`, created even with no secrets |

The container's stdout carries the launcher log, and, because the Job runs
`/bin/bash -x`, a trace of each `cloud-launcher.sh` command with the two URL
arguments (L). `kubectl logs` on a live engine therefore shows the config URLs
and the session id; the token is not in that trace.

## The shared library and crane's log upload

`bzm_common_library` 0.2.22 is in this image; crane carries its own copy, not
read (CRANE_INTERNALS, Open questions). In this version, crane's log
"carousel" uploads rotated log chunks with `put_object` to an S3-compatible
bucket, under `<prefix>/<retain>-<buckets>/<n>`, and keeps a `.current`
pointer. Credentials come from `GET {A_ENVIRONMENT}/api/v4/credentials/s3-creds/<harbor>/<ship>`
with `X-Auth-Token: AUTH_TOKEN`, refreshed every `S3_CRED_INTERVAL` seconds.
After a failed upload it waits 10 minutes. M (this copy:
`logging/handlers/carousel.py`, `object/s3.py`:105-140); I (crane's copy
behaves the same)

## Open questions

- What derives `-Xms3328m -Xmx6656m` in the run configuration. It is
  81.25% of 8192 MiB with `-Xms` at half, and only an 8Gi engine was measured.
  A run at 4Gi, or a location with `engineXmx` set, would show whether it
  follows the limit or the location.
- What a location's `engineXmx` writes into the run config (I:
  `modules.jmeter.memory-xmx`, or `JVM_ARGS`).
- The run configuration of a Selenium, Gatling, Playwright or secrets test.
  Only a JMX test with no secrets was captured, so the secrets proxy, the
  Flask server, `playwright-wait` and `func-sender` are read from code only.
- How `libhostspriv.so` matches a name, and whether it matches subdomains.
- Why a plugin-manager step did not appear in `bzt.log` for the live JMX run.
- Whether engine 2.4.540 differs from 2.4.533 in anything above.
