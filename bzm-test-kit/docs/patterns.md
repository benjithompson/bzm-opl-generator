# Patterns: add one capability to a test

Each pattern is the smallest change that adds one capability. Add only the
patterns a test needs. JMeter `requests` syntax is shown unless the heading
names another executor.

## Run on a named location

```yaml
execution:
- executor: jmeter
  concurrency: 50
  ramp-up: 2m
  hold-for: 10m
  scenario: main
  locations:
    harbor-0123456789abcdef01234567: 1   # private location; public: us-east4-a
```

`concurrency` is the total for all engines. Two or more locations take
weights: `{a: 3, b: 1}` sends 75 % of the users to `a`.

## Same YAML on a laptop and on BlazeMeter

```yaml
  concurrency:
    local: 1
    cloud: 200
```

`bzt test.yml` uses `local`. BlazeMeter and `bzt test.yml -cloud` use `cloud`.

## Test data from a CSV file

```yaml
scenarios:
  main:
    data-sources:
    - path: users.csv            # bare name, no header row
      variable-names: username,password
    requests:
    - url: /login
      method: POST
      body:
        user: ${username}
        pass: ${password}
```

Python executors: open `users.csv` from the working directory. Each engine
reads the whole file unless the test turns on "split CSV files".

## Take a value from one response and send it in the next (correlation)

```yaml
    requests:
    - url: /login
      extract-regexp:
        csrf:
          regexp: name="csrf" value="([^"]+)"
          default: NOT_FOUND
    - url: /account
      method: POST
      body:
        csrf: ${csrf}
```

For JSON: `extract-jsonpath: {token: {jsonpath: $.token, default: NOT_FOUND}}`.
Gatling needs the dict form with `default` and `match-no`.

## Check the response

```yaml
      assert:
      - Welcome                        # body contains the text
      - contains: ['200']
        subject: http-code
        regexp: false
      assert-jsonpath:
      - jsonpath: $.status
        expected-value: ok
```

## Group requests into one transaction

```yaml
    requests:
    - transaction: checkout
      do:
      - url: /cart
      - url: /pay
        method: POST
```

## Think time

```yaml
scenarios:
  main:
    think-time: uniform(2s, 1s)   # JMeter: 2 s +/- 1 s; other executors use 2 s
```

## Headers on every request

```yaml
scenarios:
  main:
    headers:
      Authorization: Bearer ${token}
      User-Agent: bzm-test
```

## A secret

Create the secret in BlazeMeter (Settings → Secrets), then:

```yaml
        token: ${__P(BZM_SECRET_api_token,local-value)}   # JMeter
```

```python
token = os.getenv("BZM_SECRET_api_token", "local-value")   # Python
```

## A target throughput (JMeter only)

```yaml
execution:
- executor: jmeter
  concurrency: 50
  throughput: 100        # requests per second, total
  ramp-up: 1m
  hold-for: 10m
  scenario: main
```

## Pick the JMeter version and properties

```yaml
modules:
  jmeter:
    version: 5.6.3       # 5.5 or 5.6.3 are in the engine
    properties:
      host: api.example.com   # ${__P(host)} in the JMX
```

## Change the Java version (BlazeMeter engine only)

```yaml
modules:
  version-switch:
    switch-java: 17      # 8, 11, 17, 21 or 25
```

## Different data per engine

```python
import os
engine = int(os.getenv("TAURUS_SESSIONS_INDEX", "1"))    # 1-based
engines = int(os.getenv("TAURUS_SESSIONS_TOTAL", "1"))
```

JMeter: `${__groovy(System.getenv('TAURUS_SESSIONS_INDEX') ?: '1')}`.

## A Python package that is not in the engine

```yaml
services:
- module: pip-install
  packages: [faker]
```

The engine downloads it from PyPI at run time. On a closed network the install
fails; the failure is only logged.

## Add a header to every scenario (BlazeMeter engine only)

```yaml
modules:
  forced-headers:
    headers:
      X-Load-Test: "true"
```

This engine service merges the headers into each scenario's `headers`. Only
executors that read `headers` send them: jmeter, gatling, locust, apiritif,
ab, siege. It has no effect on a laptop.
