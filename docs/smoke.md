# After installing: `smoke`

`smoke` checks an agent that you have already deployed. It reads the agent in
your cluster, the agent in BlazeMeter, and the configuration crane runs with.
Each check is reported as `PASS`, `WARN`, `UNREAD`, `SKIP` or `FAIL`, with its
evidence and, where something is wrong, the fix.

`smoke` does not create, deploy, change or delete anything. It does not create a
cluster, and it does not change a test. With `--run-test` it also starts one
test that you name. That is a real run in your BlazeMeter account.

```
bzm-opl-gen smoke --api-key api-key.json -n <namespace>
bzm-opl-gen smoke --api-key api-key.json -n <namespace> --harbor-id <harbor-id> --ship-id <ship-id>
bzm-opl-gen smoke --api-key api-key.json -n <namespace> --run-test <test-id>
bzm-opl-gen smoke --api-key api-key.json -n <namespace> --json
```

| flag | default | what it sets |
|---|---|---|
| `--api-key` | the environment, then the saved key | the BlazeMeter API key file |
| `-n`, `--namespace` | required | the namespace the agent was deployed to |
| `--harbor-id` | read from the deployed agent | the location id |
| `--ship-id` | read from the deployed agent | the agent id |
| `--run-test` | off | a test id. Starts that test and checks the engine crane creates for it |
| `--engine-timeout` | `420` | with `--run-test`: seconds to wait for the engine pod |
| `--timeout` | `900` | with `--run-test`: seconds to wait for the run to end before it is stopped |
| `--json` | off | the report as data, for a script or an MCP client |

`smoke` uses `oc` if it is installed, else `kubectl`, with the current context.
It needs `get` and `list` on `deployments`, `pods` and `configmaps` in the
namespace, and `get` on each Secret crane reads. From a Secret it reads the
key names only, never the values. To count the certificates in the CA bundle inside
the crane pod it needs `create` on `pods/exec`. A read that the cluster refuses
is reported as `UNREAD`, never as a failure.

## The stages

### 1. The agent in the cluster

| check | passes when |
|---|---|
| `crane-deployment` | the crane Deployment has all its replicas ready |
| `crane-pod` | the crane pod is running and ready. A pod that restarted and recovered is a `WARN`, with the reason of the last exit |
| `configmap` | the ConfigMap crane reads is in the namespace. An agent that sets its variables inline in the Deployment (BlazeMeter's `helm-crane` chart, or BlazeMeter's kubectl manifest) names no ConfigMap, and passes |
| `credential` | the Secret crane reads holds `AUTH_TOKEN`, and every key that crane's env reads from a Secret is there. A token in the ConfigMap or written inline in the Deployment is a `WARN`: anyone who may read ConfigMaps or Deployments can read it |
| `agent-ids` | the location and agent ids are known. They are read from crane's variables, else from the Deployment's `harbor_id` and `ship_id` labels, when you do not give them. Ids you give that do not match the deployed agent are a `FAIL`, and the report then checks the deployed agent |

### 2. The agent in BlazeMeter

| check | passes when |
|---|---|
| `agent` | the agent reports now: its state is `idle` or `running`, and its last heartbeat is less than 120 seconds old |
| `location` | the location has slots and threads per engine set. Without them, BlazeMeter refuses every test start with 403 `Not enough available resources` |

### 3. The configuration crane runs with

Crane's variables are the ConfigMap's data with the Deployment's inline `env`
over it, as Kubernetes merges them. A variable that a Secret supplies is not
read.

| check | passes when |
|---|---|
| `engine-sizing` | crane's variables set `KUBERNETES_RESOURCES_LIMITS_CPU` and `_MEMORY`, and `KUBERNETES_RESOURCES_DEFAULT_CPU` and `_MEM` equal to them, at 2 CPU and 8Gi or more. Then every engine requests what it is limited to (QoS `Guaranteed`). Below 2 CPU or 8Gi is a `FAIL`: BlazeMeter needs that much per engine |
| `engine-overrides` | the location's `overrideCPU` and `overrideMemory` are not set, or equal the limits, or `KUBERNETES_RESOURCES_ALLOCATION_MODE` is `LIMITS`. In any other mode they replace the engine requests, and a value below 2 CPU or 8192 MB is a `FAIL` |
| `ca-trust` | no CA bundle is configured, or the bundle is mounted in crane, holds certificates, and reaches the engines through `KUBERNETES_CA_BUNDLE_MOUNT` |
| `proxy` | no proxy is configured, or `NO_PROXY` names `kubernetes.default` and the proxy credentials are not in the ConfigMap or the Deployment. Credentials are never printed |
| `registry` | the images come from BlazeMeter's registry, or from your registry with `IMAGE_OVERRIDES` naming every image the location uses |

### 4. One real engine run (`--run-test`)

This stage starts the test you name. Before it starts the test, `smoke` prints
what it will do: the test, the location, and how long it waits. The run uses
the test's own load settings.

The test must already run on this location. `smoke` never repoints a test. A
test whose locations do not include this location is a `FAIL`, and the test is
not started. To point it here, open the test in BlazeMeter and choose the
private location under Load Distribution. For a Taurus script, name it under
`execution` as `locations: harbor-<harbor-id>: 1`. A Taurus script test keeps its
locations in the script, which the API does not show, so the run goes ahead.
When crane starts an engine in the namespace for the run, that proves the target
and `test-target` passes; when none starts, it stays `UNREAD`.

No test starts when an earlier check failed or the agent is not reporting. The
stage then shows `SKIP`.

| check | passes when |
|---|---|
| `test-target` | the test runs on this location |
| `engine-pod` | crane creates an engine pod within `--engine-timeout` |
| `engine-size` | the engine's limits are the ones in crane's variables |
| `engine-qos` | the engine's QoS class is `Guaranteed`: its requests equal its limits |
| `engine-config` | the engine image comes from your registry (with a private registry), and the CA bundle and `HTTPS_PROXY` reach the engine where they are configured |
| `engine-heap` | the JVM heap is under the memory limit and more than half of it. Outside that range it is a `WARN`. When the pod spec sets no `-Xmx`, the heap is read from the JMeter process while the run is under way: Taurus sets it there (measured: `-Xmx6656m` in an 8Gi engine). A run that ends before JMeter is read leaves it `UNREAD` |
| `run-status` | the run ends as `ENDED` within `--timeout` |
| `run-samples` | the run produced samples, and not every sample failed |
| `engine-exit` | Taurus exited 0. An engine that stops partway can still end as `ENDED` |

A run that has not ended within `--timeout`, or whose engine never appeared, is
stopped. A run proves the engine's egress only if the test's samplers make real
requests.

### 5. Triage on a failure

When any check fails, `smoke` runs [`triage`](triage.md) on the namespace and
adds its findings to the report. They name the cause that events, pod statuses
and crane's log show.

## Statuses and exit status

| status | meaning |
|---|---|
| `PASS` | checked and correct |
| `WARN` | works, and can cause a problem later |
| `UNREAD` | the read was refused or not answered. This is not a failure, and a report with `UNREAD` checks can miss one |
| `SKIP` | not checked, because what it depends on failed or is absent |
| `FAIL` | the agent cannot run tests as it is |

| exit | when |
|---|---|
| `0` | no `FAIL`. `WARN`, `UNREAD` and `SKIP` still exit 0, as in `doctor` and `triage` |
| `1` | at least one `FAIL`, or a refused command line (for example a bad timeout) |

A report in which nothing could be read says so in its last line.

## From an MCP client

`opl_agent smoke` with `{namespace, harbor_id?, ship_id?}` returns the same
document as `--json`, plus `next`. It runs stages 1 to 3 and reads only.
`run_test` starts a test, and is refused unless the server runs with
`BZM_OPL_ENABLE_LIVETEST=1`. See [mcp.md](mcp.md).
