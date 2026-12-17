# Helm output format

`--format helm` gives you BlazeMeter's own chart,
[helm-crane](https://github.com/Blazemeter/helm-crane), and a values file for
your location:

```
bzm-opl-gen generate --format helm --namespace my-project \
    --auth-token <token> -o out/

cd out
kubectl get namespace my-project >/dev/null 2>&1 || kubectl create namespace my-project
kubectl -n my-project apply -f bzm_secret.yaml
helm install crane ./helm-crane -n my-project -f crane-values.yaml
```

| File | What it is |
|---|---|
| `helm-crane/` | BlazeMeter's helm-crane chart, unchanged. The bundle carries a copy so that an install needs no network access to GitHub. Its version is in `helm-crane/Chart.yaml`. |
| `crane-values.yaml` | The values for this location. It holds no credential. |
| `bzm_secret.yaml` | The Secret `blazemeter-secret`, with `AUTH_TOKEN`, `HARBOR_ID` and `SHIP_ID`. The chart reads all three from it (`env.fromSecret`). With `--no-secret` there is no Secret, and the values file holds the token in plain text. |

You can also use the values file with a helm-crane chart that you downloaded
from its releases page. Check that its version matches, or read its
`values.yaml` for changed keys.

`helm template crane ./helm-crane -n my-project -f crane-values.yaml` prints
every object before you install.

## What the values set

| helm-crane value | Set from | Why |
|---|---|---|
| `env.fromSecret` | `use_secret` | The token stays out of the Deployment spec. |
| `imageOverride.craneImage`, `tag` | the location's crane version | The agent runs the version the location expects. BlazeMeter's `latest` tags are stale. |
| `imageOverride.auto_update` | `auto_update` (off by default) | See [Upgrades](#upgrades). |
| `imageOverride.docker_registry`, `executorImages` | `private_registry` | Every image comes from your registry. |
| `resourcesExecutors` | `engine_cpu_limit`, `engine_mem_limit` | Each engine requests and is limited to 2 CPU / 8Gi or more (QoS `Guaranteed`). |
| `non_privilege_container` | `restrict_engines`, `platform` | Crane and its engines run as a non-root user with no capabilities. On OpenShift the user is left to the SCC. |
| `non_privilege_pod_crane` | always | Crane's pod meets the `restricted` Pod Security Standard. |
| `labelsCrane` | the location and agent ids | `harbor_id` and `ship_id` label crane's pod. A blank id is a marker, which the API server refuses. |
| `probes.livenessProbe` | always | Crane can take minutes to start its health server. The chart's 5 s delay restarts it in a loop. |
| `proxy`, `ca_bundle` | `proxy`, `ca_bundle` | See below. |
| `service_virtualization` | `sv_ingress` (nginx or istio) | See [Service virtualization](#service-virtualization). |
| `nodeSelector*`, `toleration*` | placement options | Crane and engines can have different placement. |

## Engine size

Engines request and are limited to 2 CPU and 8Gi by default. That is
BlazeMeter's minimum per engine, and the generator refuses a smaller size.

The chart cannot set `KUBERNETES_RESOURCES_ALLOCATION_MODE`. So if the
location in BlazeMeter has `overrideCPU` or `overrideMemory`, crane uses those
values as the engine requests. When they are below the minimum, `facts`,
`generate` and the bundle README warn. Clear or raise them in the location's
settings. The manifests format sets `ALLOCATION_MODE=LIMITS` and is not
affected.

## Proxy and CA bundle

The chart writes the proxy values into YAML without quotes, so a `no_proxy`
that starts with `*` breaks the install (helm-crane 1.9.0). The values file
writes each proxy value with its own quotes to prevent this.

The chart builds its CA ConfigMap from files in the chart directory. Its own
`.helmignore` drops `.crt`, `.key` and `.pem` files, so those reach the
ConfigMap empty. The bundle writes the certificate as
`helm-crane/ca-bundle.cer` and `helm-crane/aws-ca-bundle.cer`, with the same
content. With `--ca-placeholder`, copy your PEM to both names before you
install. The chart cannot use a ConfigMap you manage
(`ca_existing_configmap`) or OpenShift's injected bundle
(`ca_openshift_inject`). Use `--format manifests` for those.

## Service virtualization

The chart publishes virtual services through nginx or istio. For contour or an
OpenShift Route, use `--format manifests`. With istio, the chart creates its own
Gateway, `crane-gateway`, and the TLS Secret named by `--sv-tls-secret` must be
in the `istio-system` namespace. See
[service virtualization](service-virtualization.md).

## Upgrades

Auto-update is **off by default**, unlike BlazeMeter's own manifest. With it
on, crane rewrites its own Deployment within seconds of install, and the next
`helm upgrade` fails on a field-ownership conflict that `--force-conflicts`
does not recover. With it off, Helm is the only writer: change
`imageOverride.tag` and run `helm upgrade`. An agent far behind loses
BlazeMeter support.

## What the chart cannot carry

These options are listed in the bundle README when set, and are not applied:

| Option | Why |
|---|---|
| `extra_env` | The chart has no field for extra agent variables. |
| `cluster_rbac` | The chart always creates the `nodes` ClusterRole. |
| `service_type` | The chart sets `CLUSTERIP` with service virtualization, and leaves crane's default (`NODEPORT`) otherwise. |
| `sv_istio_gateway` | The chart creates its own Gateway. |
| `crane_ephemeral_storage` | The chart has no ephemeral-storage field for crane's pod. |
| `registry_auth` | The chart has no registry credentials; use `pull_secret`. |

`pull_secret`: the chart's ServiceAccount cannot carry `imagePullSecrets`, so
the README creates the ServiceAccount with the pull secret before the install,
and the values tell the chart not to create it.

## `helm test`

`helm test crane -n my-project` runs BlazeMeter's check pod. It pulls
`gcr.io/verdant-bulwark-278/cranehook`, so a cluster that pulls only from a
private registry needs that image mirrored first.
