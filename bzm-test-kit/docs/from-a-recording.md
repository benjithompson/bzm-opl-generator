# From a Chrome extension recording to a working test

The BlazeMeter Chrome extension ("BlazeMeter | The Continuous Testing
Platform", version 6.6) records a browser session. **Save...** writes one of
three files. (D)

| You saved | What the file is | Test type in BlazeMeter | Example to start from |
|---|---|---|---|
| **JMX – for Load tests only** | A JMeter plan: a thread group, one transaction controller per recorded step, the HTTP requests | Performance | [`jmeter-jmx`](../examples/jmeter-jmx/) |
| **Selenium only – for UX tests only** | A Taurus YAML with `executor: selenium` and browser actions | GUI Functional (script mode), or Performance as a browser test | [`selenium-yaml`](../examples/selenium-yaml/) |
| **Taurus YAML of JMeter & Selenium** | A Taurus YAML that runs JMeter load and one Selenium browser together | Performance | [`recording-combined`](../examples/recording-combined/) |

The extension's **Edit** page can also export the recording as a Taurus YAML
with JMeter `requests`. Start from [`jmeter-yaml`](../examples/jmeter-yaml/) for
that file. (D)

The extension does no correlation. A recording replays the exact values it
saw, including session tokens. (D)

## Before you record

Set these in the extension's advanced options. They save work later. (D)

| Option | Set it to | Why |
|---|---|---|
| Filter Pattern | Only the hosts of the system under test, for example `https://*.example.com/*` | Leaves out analytics, fonts and ad hosts |
| Requests to Record | Only Top-Level Requests | JMeter fetches page resources itself when you want them |
| Disable Browser Cache | On | Records every request a new user makes |
| Export ID Locators | Off when the page makes its IDs at run time | Recorded IDs fail on the next run |

Record one user journey per recording. Name each step in the extension: the
step name becomes the transaction label in the results.

## Path A: JMX

1. Open the JMX in JMeter (5.5 or 5.6.3, the versions in the engine).
2. **Correlate.** Run it once with one thread and the View Results Tree
   listener. For each request that fails or returns a login page, find the
   recorded value that the server made (a CSRF token, a session id, a
   `__VIEWSTATE`). Add a Regular Expression Extractor or JSON Extractor to the
   response that first returns the value, and replace the recorded value with
   `${variable}`.
3. **Add assertions.** The recording has none. Add one Response Assertion per
   transaction that checks text only the right page shows. Without it, an
   error page counts as a success.
4. **Remove noise.** Disable samplers for hosts you do not test.
5. **Parameterise data** that must differ per user (log-ins, search terms)
   with a CSV Data Set Config. Give the file a bare name: `users.csv`.
6. Upload the JMX (and every CSV) as a Performance test. A YAML is optional.
   Add [`test.yml`](../examples/jmeter-jmx/test.yml) only when you want the
   load, the JMeter version or properties kept as code.

When you use a YAML, its load replaces the thread groups in the JMX: Taurus
changes every enabled thread group to a Concurrency Thread Group with the YAML
values. Stepping, Ultimate and Arrivals thread group schedules are lost. (M)

## Path B: Selenium YAML

Check the exported YAML against this list. Each item is a known failure. (M)

| Check | Fix |
|---|---|
| `browser` is missing | Add `browser: Chrome`. The Taurus default is Firefox. |
| `waitFor...(selector)` has one argument | Add the condition: `waitForByCSS(#id, visible): 10s`. Conditions: present, visible, clickable, notpresent, notvisible, notclickable. |
| `wait...` or `waitBy...` action | Replace it with `waitFor...`. `wait` fails to build. |
| `headless: true` | Remove it. It has no effect with Selenium 4, and the engine has a virtual display. |
| `switchFrame(relative=top)` | Replace it with `switchFrame(relative=parent)` (repeat it as needed). The `top` form fails with Selenium 4. |
| A locator with a generated ID (`#ember123`, `#j_id0:...`) | Use a CSS or name locator, or the dict form with more than one locator (below). |
| No assertion | Add `assertTitle(...)` or `assertTextByCSS(selector): text` at the end of each step. |
| An assertion directly after a click that opens a new page | Add `waitForByCSS(<element of the new page>, visible): 10s` between them. Without it the check can read the old page: 2 of 42 checks failed this way on BlazeMeter. |
| `script:` points to a `.py` or `.java` file | A GUI Functional test needs the actions inline in the YAML. |

Dict form with fallback locators (the first that matches wins):

```yaml
- type: click
  locators:
  - css: button.submit
  - xpath: //button[text()='Submit']
  param: null
  value: null
```

Load from a browser test is small. Each virtual user runs one Chrome.
BlazeMeter allows at most 4 browser users per engine. (D) For load, use Path A
or C.

A GUI Functional test runs 1 user for 1 iteration, whatever the YAML says. (M)

## Path C: JMeter and Selenium combined

The YAML holds two executions: JMeter for the load and Selenium for one
browser that measures what a user sees during the load. Check the Selenium
part against the Path B list and the JMeter part against Path A steps 2–5.

BlazeMeter's End User Experience (EUX) monitoring runs the same idea from a JMX
plus a Selenium YAML. BlazeMeter documents these limits for EUX: a Pro plan or
higher, at least 4 engines, Selenium actions inline, and no private location
with more than one agent. (D)

BlazeMeter ran each execution of the combined example on its own engine: two
sessions, each with `TAURUS_SESSIONS_TOTAL=1`. A combined test therefore uses
at least two engines. (L, BlazeMeter public location)

The exact file that the combined export writes was not seen. The example
shows the Taurus form that runs. (I)

## After the first run

1. Run the test with 1 user for 1 or 2 minutes before you scale it.
2. Open the error tab. A failed assertion means the page was wrong; a
   connection error means the engine cannot reach the host.
3. Download `admin-artifacts.zip` from the run's logs. Its `effective.yml` is
   the configuration that the engine ran, after every merge.
