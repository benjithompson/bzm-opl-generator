"""The helm bundle: BlazeMeter's helm-crane chart, copied unchanged, plus a
values file for it built from the options.

tests/helm_parity.py renders the chart with these values and checks the crane
Deployment and RBAC against `objects()`, the model the security review reads.
"""

import json
import os

from .bundle_env import proxy_env
from .bundle_names import (CHART_DIR, CLUSTERROLE_FILE, HELM_AWS_CA_FILE,
                           HELM_CA_FILE,
                           CLUSTERROLEBINDING_FILE, DEPLOYMENT_FILE, HELM_DIR,
                           HELM_RELEASE, HELM_VALUES_FILE, MIRROR_SCRIPT_FILE,
                           NODEPOOLS_FILE, ROLE_FILE, ROLEBINDING_FILE,
                           SECRET_FILE, SECRET_NAME, SERVICEACCOUNT_FILE)
from .bundle_options import (auto_update, cli, crane_scheduling, engine_request,
                             engine_scheduling, engine_size, separate_pools,
                             service_account)
from .ca_trust import CA_MOUNT_PATH
from .footprint import (CRANE_CPU_LIMIT, CRANE_CPU_REQUEST, CRANE_MEM_LIMIT,
                        CRANE_MEM_REQUEST, PUBLIC_REGISTRY)
from .image_registry import crane_image, image_overrides, mirror_script
from .nodepools import nodepools_md
from .quantity import format_cpu, format_memory
from .quoting import yq
from .readme_parts import (bundle_table, ca_slot_block, create_namespace_cmd,
                           deploy_steps, ignored_block, location_bullet,
                           placeholder_block, requests_bullet, sa_bullet,
                           sizing_bullet, sv_bullet, verify_block)
from .service_virt import sv_cfg

CA_FILE = HELM_CA_FILE
AWS_CA_FILE = HELM_AWS_CA_FILE

# Ingress backends the chart can configure.
CHART_SV_INGRESS = ("nginx", "istio")

# Crane's liveness probe. Crane can take minutes to start its health server
# (CRANE_INTERNALS.md, Health and readiness); the chart's 5 s delay with 5
# failures restarts it before then.
LIVENESS_INITIAL_DELAY = 300


def chart_version():
    """The vendored chart's version, from its Chart.yaml."""
    with open(os.path.join(HELM_DIR, "Chart.yaml")) as f:
        for line in f:
            if line.startswith("version:"):
                return line.split(":", 1)[1].strip()
    raise ValueError("the bundled helm-crane chart has no version")


def _chart_files():
    """The chart, keyed by its path in the bundle."""
    out = {}
    for root, _, names in os.walk(HELM_DIR):
        for name in sorted(names):
            rel = os.path.relpath(os.path.join(root, name), HELM_DIR)
            with open(os.path.join(root, name)) as f:
                out[f"{CHART_DIR}/{rel}"] = f.read()
    return out


def validate(facts, o, ca):
    """ValueError for a choice the chart has no field for. Ignored options are
    in IGNORED_BY_FORMAT instead and never reach here."""
    sv = sv_cfg(facts, o)
    if sv and sv["type"] not in CHART_SV_INGRESS:
        raise ValueError(
            f"sv_ingress {sv['type']}: the helm-crane chart publishes virtual "
            f"services through nginx or istio only. Use --format manifests "
            f"for {sv['type']}.")
    if ca and ca["mode"] in ("existing", "inject"):
        option = ("ca_existing_configmap" if ca["mode"] == "existing"
                  else "ca_openshift_inject")
        raise ValueError(
            f"{option}: the helm-crane chart builds its CA ConfigMap from a "
            f"file in the chart. Give the PEM with ca_bundle or ca_bundle_slot, "
            f"or use --format manifests.")


def _security(o):
    """(crane container settings, crane pod securityContext) as values.

    restrict_engines is the chart's non_privilege_container: it sets crane's
    container securityContext and INHERIT_RUNNING_USER_AND_GROUP together. On
    openshift the user and group are null, so the SCC assigns them.
    """
    uid = None if o["platform"] == "openshift" else o["run_as_user"]
    container = {"enable": bool(o["restrict_engines"]),
                 "runAsUser": uid, "runAsGroup": uid}
    pod = {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}}
    return container, pod


def _images(facts, o):
    """The chart's imageOverride section."""
    repo, _, tag = crane_image(facts, o).rpartition(":")
    executor = image_overrides(facts, o) if o["private_registry"] else {}
    return {
        "docker_registry": o["private_registry"] or PUBLIC_REGISTRY,
        "craneImage": repo,
        "tag": tag,
        "auto_update": auto_update(o),
        "auto_update_running_containers": False,
        "pullPolicy": "Always",
        "executorImages": executor,
    }


def _chart_quoted(text):
    """A proxy value with its own double quotes. The chart writes these three
    values into YAML unquoted, so `*.corp.example` reads as an alias and the
    install fails (helm-crane 1.9.0)."""
    return json.dumps(text) if text else ""


def values(facts, o, ca):
    """The values as a dict, in the chart's vocabulary."""
    container, pod = _security(o)
    req_cpu, req_mem = engine_request(o)
    cpu_limit, mem_limit = engine_size(o)
    crane_sel, crane_tol = crane_scheduling(o)
    eng_sel, eng_tol = engine_scheduling(o)
    sv = sv_cfg(facts, o)
    proxy = proxy_env(o) if o["proxy"] else {}
    v = {
        "deployment": {"serviceAccount": {
            "create": bool(o["service_account_create"] and not o["pull_secret"]),
            "name": service_account(o)}},
        "env": ({"fromSecret": {"enable": True, "secretName": SECRET_NAME,
                                "authTokenKey": "AUTH_TOKEN",
                                "harbourIdKey": "HARBOR_ID",
                                "shipIdKey": "SHIP_ID"}}
                if o["use_secret"] else
                {"authtoken": o["auth_token"], "harbour_id": facts["harbor_id"],
                 "ship_id": o["ship_id"]}),
        "imageOverride": _images(facts, o),
        "proxy": ({"enable": True,
                   "http_path": _chart_quoted(proxy.get("HTTP_PROXY", "")),
                   "https_path": _chart_quoted(proxy.get("HTTPS_PROXY", "")),
                   "no_proxy": _chart_quoted(proxy["NO_PROXY"])}
                  if proxy else {"enable": False}),
        "ca_bundle": ({"enable": True, "request_ca_bundle": CA_FILE,
                       "aws_ca_bundle": AWS_CA_FILE,
                       "volume": {"volume_name": "volume-cm",
                                  "mount_path": CA_MOUNT_PATH,
                                  "readOnly": True}}
                      if ca else {"enable": False}),
        "non_privilege_container": container,
        "non_privilege_pod_crane": {"enable": True, "podSecurityContext": pod},
        "service_virtualization": ({"enable": True, "ingressType": sv["type"],
                                    "credentialName": sv["tls_secret"],
                                    "web_expose_subdomain": sv["subdomain"]}
                                   if sv else {"enable": False}),
        # harbor_id and ship_id label crane's pod, as the manifests do. A blank
        # id is a marker, which the API server refuses as a label value.
        "labelsCrane": {"enable": True, "syntax": {
            "harbor_id": facts["harbor_id"], "ship_id": o["ship_id"]}},
        "tolerationCrane": {"enable": bool(crane_tol), "syntax": crane_tol or None},
        "nodeSelectorCrane": {"enable": bool(crane_sel), "syntax": crane_sel or None},
        "tolerationExecutors": {"enable": bool(eng_tol), "syntax": eng_tol or None},
        "nodeSelectorExecutor": {"enable": bool(eng_sel), "syntax": eng_sel or None},
        "resourcesCrane": {
            "requests": {"CPU": CRANE_CPU_REQUEST, "MEM": CRANE_MEM_REQUEST},
            "limits": {"CPU": CRANE_CPU_LIMIT, "MEM": CRANE_MEM_LIMIT}},
        "resourcesExecutors": {
            "requests": {"CPU": req_cpu, "MEM": int(req_mem),
                         "storage": o["engine_ephemeral_request_mb"]},
            "limits": {"CPU": format_cpu(cpu_limit), "MEM": format_memory(mem_limit),
                       "storage": o["engine_ephemeral_limit_mb"]}},
        "probes": {"enable": True, "livenessProbe": {
            "initialDelaySeconds": LIVENESS_INITIAL_DELAY, "failureThreshold": 3}},
    }
    return v


# Maps written as one line of JSON, the shape the chart's own comments show.
_FLOW_KEYS = ("syntax", "executorImages", "podSecurityContext")


def _yaml(value, indent=0):
    """`value` as block YAML lines: maps as blocks, lists and the chart's
    JSON-syntax fields as flow JSON, scalars quoted where YAML would retype
    them."""
    pad = "  " * indent
    lines = []
    for key, item in value.items():
        k = json.dumps(key) if any(c in key for c in ":/ ") else key
        if isinstance(item, dict) and item and key not in _FLOW_KEYS:
            lines.append(f"{pad}{k}:")
            lines += _yaml(item, indent + 1)
        elif isinstance(item, (dict, list)):
            lines.append(f"{pad}{k}: {json.dumps(item) if item else ('{}' if isinstance(item, dict) else '[]')}")
        elif item is None:
            lines.append(f"{pad}{k}:")
        elif isinstance(item, bool):
            lines.append(f"{pad}{k}: {'true' if item else 'false'}")
        elif isinstance(item, int):
            lines.append(f"{pad}{k}: {item}")
        else:
            lines.append(f"{pad}{k}: {yq(item)}")
    return lines


# One comment line per top-level key, for the reader of the values file.
_SECTION_NOTES = {
    "deployment": "The ServiceAccount crane runs as. The chart binds its Role to it.",
    "env": "The agent's identity and credential.",
    "imageOverride": "Crane's image, pinned to the version the location runs.",
    "proxy": "Corporate proxy for crane and the engines.",
    "ca_bundle": "Corporate CA bundle. The certificate files sit in the chart "
                 "directory.",
    "non_privilege_container": "Crane runs without privileges, and the "
                               "engines it starts inherit its user.",
    "non_privilege_pod_crane": "Crane's pod meets the restricted Pod Security "
                               "Standard.",
    "service_virtualization": "How crane publishes virtual services.",
    "labelsCrane": "Labels on crane's Deployment and pod.",
    "tolerationCrane": "Where crane and the engines run.",
    "resourcesCrane": "Crane's own resources.",
    "resourcesExecutors": "Every engine requests and is limited to the same "
                          "amount (QoS Guaranteed).",
    "probes": "Crane can take minutes to start; a shorter delay restarts it "
              "in a loop.",
}


def values_yaml(facts, o, ca):
    """The values file, with a header and one comment per section."""
    head = [
        f"# Values for BlazeMeter's helm-crane chart {chart_version()}, for",
        f"# location {facts.get('harbor_name') or facts['harbor_id']} "
        f"({facts['harbor_id']}).",
        "# Generated by bzm-opl-gen. Re-generating overwrites this file.",
        "#",
        f"#   helm install {HELM_RELEASE} ./{CHART_DIR} -n {o['namespace']} "
        f"-f {HELM_VALUES_FILE}",
        "",
    ]
    lines = []
    for key, item in values(facts, o, ca).items():
        if key in _SECTION_NOTES:
            lines.append(f"# {_SECTION_NOTES[key]}")
        lines += _yaml({key: item})
        lines.append("")
    return "\n".join(head + lines).rstrip() + "\n"


def secret_yaml(facts, o):
    """The Secret the chart reads AUTH_TOKEN, HARBOR_ID and SHIP_ID from."""
    return f"""apiVersion: v1
kind: Secret
metadata:
  name: {SECRET_NAME}
  namespace: {o['namespace']}
type: Opaque
stringData:
  AUTH_TOKEN: {yq(o['auth_token'])}
  HARBOR_ID: {yq(facts['harbor_id'])}
  SHIP_ID: {yq(o['ship_id'])}
"""


# The chart's RBAC (templates/rbac-ns.yaml, rbac-cluster.yaml), as
# (apiGroups, resources, verbs). tests/helm_parity.py holds these equal to the
# rendered chart.
CHART_ROLE_RULES = (
    ([""], ["pods/exec"], ["create"]),
    ([""], ["secrets"], ["create", "list", "update", "patch", "delete"]),
    ([""], ["pods", "pods/log"], ["get", "list"]),
    (["extensions", "apps", "batch", ""],
     ["pods", "services", "endpoints", "daemonsets", "pods/*", "pods/exec",
      "deployments", "replicasets", "ingresses", "deployments/scale", "jobs"],
     ["get", "list", "watch", "create", "update", "patch", "delete",
      "deletecollection", "createcollection"]),
)
CHART_SV_RULES = {
    "istio": (["networking.istio.io"],
              ["destinationrules", "virtualservices", "gateways"],
              ["get", "list", "create", "delete", "patch", "update"]),
    "nginx": (["networking.k8s.io"], ["virtualservices", "gateways", "ingresses"],
              ["get", "list", "create", "delete", "patch", "update"]),
}
CHART_CLUSTER_RULES = (
    ([""], ["nodes"], ["get", "list", "update", "watch", "patch"]),
)


def _flow(items):
    return "[" + ", ".join(json.dumps(i) for i in items) + "]"


def _rules_yaml(rules):
    return "\n".join(f"  - apiGroups: {_flow(g)}\n    resources: {_flow(r)}\n"
                     f"    verbs: {_flow(v)}" for g, r, v in rules)


def crane_env(facts, o, ca):
    """The literal variables the chart sets on crane, as {name: value}, in its
    order. Variables taken from the Secret are left out."""
    v = values(facts, o, ca)
    images = v["imageOverride"]
    overrides = {k: x for k, x in images["executorImages"].items() if x}
    overrides.setdefault("blazemeter/crane:latest",
                         f"{images['craneImage']}:{images['tag']}")
    env = {}
    if not o["use_secret"]:
        env.update(AUTH_TOKEN=str(o["auth_token"]), HARBOR_ID=facts["harbor_id"],
                   SHIP_ID=str(o["ship_id"]))
    env.update(CONTAINER_MANAGER_TYPE="KUBERNETES",
               IMAGE_OVERRIDES=json.dumps(overrides, separators=(",", ":"),
                                          sort_keys=True),
               DOCKER_REGISTRY=images["docker_registry"],
               AUTO_KUBERNETES_UPDATE=str(images["auto_update"]).lower(),
               AUTO_UPDATE_CONTAINERS_WHILE_RUNNING="false")
    if o["proxy"]:
        env.update({k: x for k, x in proxy_env(o).items() if x})
    if ca:
        env.update(
            REQUESTS_CA_BUNDLE=f"{CA_MOUNT_PATH}/{CA_FILE}",
            AWS_CA_BUNDLE=f"{CA_MOUNT_PATH}/{AWS_CA_FILE}",
            KUBERNETES_CA_BUNDLE_MOUNT=(
                f"REQUESTS_CA_BUNDLE={HELM_RELEASE}-configmap={CA_FILE}:"
                f"AWS_CA_BUNDLE={HELM_RELEASE}-configmap={AWS_CA_FILE}"))
    sv = v["service_virtualization"]
    if sv["enable"]:
        if sv["ingressType"] == "istio":
            env.update(KUBERNETES_WEB_EXPOSE_TYPE="ISTIO",
                       KUBERNETES_SERVICES_BLOCKING_GET="true",
                       KUBERNETES_ISTIO_GATEWAY_NAME=f"{HELM_RELEASE}-gateway")
        else:
            env.update(KUBERNETES_WEB_EXPOSE_TYPE="INGRESS",
                       KUBERNETES_INGRESS_CLASS="nginx",
                       PARALLEL_HANDLERS_COUNT="50", USE_PARALLEL_HANDLER="true",
                       RUN_HEALTH_WEB_SERVICE="true")
        env.update(KUBERNETES_WEB_EXPOSE_SUB_DOMAIN=str(sv["web_expose_subdomain"]),
                   KUBERNETES_WEB_EXPOSE_TLS_SECRET_NAME=str(sv["credentialName"]),
                   KUBERNETES_SERVICE_USE_TYPE="CLUSTERIP")
    if v["non_privilege_container"]["enable"]:
        env.update(INHERIT_RUNNING_USER_AND_GROUP="true",
                   KUBERNETES_SECURITY_CONTEXT_CAP_JSON='{"drop": ["ALL"]}')
    for key, var in (("tolerationExecutors", "KUBERNETES_TOLERATIONS_JSON"),
                     ("nodeSelectorExecutor", "KUBERNETES_NODE_SELECTOR_JSON")):
        if v[key]["enable"]:
            env[var] = json.dumps(v[key]["syntax"], separators=(",", ":"))
    res = v["resourcesExecutors"]
    env.update(KUBERNETES_RESOURCES_DEFAULT_CPU=str(res["requests"]["CPU"]),
               KUBERNETES_RESOURCES_DEFAULT_MEM=str(res["requests"]["MEM"]),
               KUBERNETES_RESOURCES_LIMITS_CPU=str(res["limits"]["CPU"]),
               KUBERNETES_RESOURCES_LIMITS_MEMORY=str(res["limits"]["MEM"]))
    if res["limits"]["storage"]:
        env["KUBERNETES_LIMITS_EPHEMERAL_STORAGE"] = str(res["limits"]["storage"])
    if res["requests"]["storage"]:
        env["KUBERNETES_REQUESTS_EPHEMERAL_STORAGE"] = str(res["requests"]["storage"])
    env["KUBERNETES_SERVICE_ACCOUNT_TOKEN_REFRESH"] = "true"
    return env


def objects(facts, o, ca):
    """The objects the chart installs with these values, as YAML text keyed
    by the manifests' file names, for the security review."""
    ns, sa = o["namespace"], service_account(o)
    v = values(facts, o, ca)
    rules = list(CHART_ROLE_RULES)
    if v["service_virtualization"]["enable"]:
        rules.append(CHART_SV_RULES[v["service_virtualization"]["ingressType"]])
    container = v["non_privilege_container"]
    ctx = ["          securityContext:",
           "            allowPrivilegeEscalation: false",
           "            capabilities:", "              drop:", "              - ALL"]
    if container["runAsUser"] is not None:
        ctx += [f"            runAsGroup: {container['runAsGroup']}",
                f"            runAsUser: {container['runAsUser']}"]
    env = "\n".join(f"          - name: {k}\n            value: {json.dumps(x)}"
                     for k, x in crane_env(facts, o, ca).items())
    out = {
        ROLE_FILE: f"""kind: Role
apiVersion: rbac.authorization.k8s.io/v1
metadata:
  name: {HELM_RELEASE}-role
  namespace: {ns}
rules:
{_rules_yaml(rules)}
""",
        ROLEBINDING_FILE: f"""kind: RoleBinding
apiVersion: rbac.authorization.k8s.io/v1
metadata:
  name: {HELM_RELEASE}-rolebinding-{sa}-{HELM_RELEASE}
  namespace: {ns}
""",
        CLUSTERROLE_FILE: f"""kind: ClusterRole
apiVersion: rbac.authorization.k8s.io/v1
metadata:
  name: {HELM_RELEASE}-clusterrole
rules:
{_rules_yaml(CHART_CLUSTER_RULES)}
""",
        CLUSTERROLEBINDING_FILE: f"""kind: ClusterRoleBinding
apiVersion: rbac.authorization.k8s.io/v1
metadata:
  name: {HELM_RELEASE}-clusterrolebinding-{sa}-{HELM_RELEASE}
""",
        DEPLOYMENT_FILE: f"""kind: Deployment
apiVersion: apps/v1
metadata:
  name: {HELM_RELEASE}
  namespace: {ns}
spec:
  replicas: 1
  template:
    spec:
      serviceAccountName: {sa}
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: crane-container
          image: {crane_image(facts, o)}
""" + ("\n".join(ctx) + "\n" if container["enable"] else "") + f"""          livenessProbe:
            httpGet: {{ path: /healtz, port: 5000, scheme: HTTP }}
          env:
{env}
""",
    }
    if v["deployment"]["serviceAccount"]["create"]:
        out[SERVICEACCOUNT_FILE] = f"""kind: ServiceAccount
apiVersion: v1
metadata:
  name: {sa}
  namespace: {ns}
"""
    if o["use_secret"]:
        out[SECRET_FILE] = secret_yaml(facts, o)
    return out


def _install_steps(facts, o):
    """The commands that install the chart, in order."""
    kc, ns = cli(o), o["namespace"]
    steps = [create_namespace_cmd(o)]
    if o["pull_secret"] and o["service_account_create"]:
        sa = service_account(o)
        steps += [
            f"{kc} -n {ns} create serviceaccount {sa}",
            f"{kc} -n {ns} patch serviceaccount {sa} -p "
            f"'{{\"imagePullSecrets\":[{{\"name\":\"{o['pull_secret']}\"}}]}}'",
        ]
    if o["use_secret"]:
        steps.append(f"{kc} -n {ns} apply -f {SECRET_FILE}")
    steps.append(f"helm install {HELM_RELEASE} ./{CHART_DIR} -n {ns} "
                 f"-f {HELM_VALUES_FILE}")
    return "\n".join(steps)


def _upgrade_bullet(o):
    if auto_update(o):
        return ("- **Upgrading:** auto-update is on, so crane rewrites its own "
                "Deployment and\n  `helm upgrade` fails on a field conflict. "
                f"Reinstall instead, or set\n  `imageOverride.auto_update: false` "
                f"in `{HELM_VALUES_FILE}` and reinstall once.")
    return ("- **Upgrading:** auto-update is off, so Helm is the only writer "
            "of the\n  Deployment. To move to a newer agent, change "
            "`imageOverride.tag` and run\n  `helm upgrade`. An agent far behind "
            "loses BlazeMeter support.")


def _ca_note(o, ca):
    if not ca:
        return ""
    return (f"- The CA bundle is two files in `{CHART_DIR}/`: `{CA_FILE}` and "
            f"`{AWS_CA_FILE}`,\n  with the same content. The chart's "
            f".helmignore drops `.crt` and `.pem` files,\n  so keep these "
            f"names.\n")


def _readme(facts, o, ca):
    """README.md for the helm bundle."""
    token_where = (f"in {SECRET_FILE}" if o["use_secret"]
                   else f"in {HELM_VALUES_FILE} (plain text, and in the "
                        f"Deployment)")
    return f"""{bundle_table(facts, o, [("AUTH_TOKEN", token_where), ("chart", f"BlazeMeter helm-crane {chart_version()}")])}{placeholder_block(facts, o)}{ca_slot_block(o)}
## Deploy

{deploy_steps(o, "Install")}```
{_install_steps(facts, o)}
```

`{CHART_DIR}/` is BlazeMeter's helm-crane chart
(https://github.com/Blazemeter/helm-crane), unchanged. `{HELM_VALUES_FILE}`
holds everything specific to this location. `helm template {HELM_RELEASE}
./{CHART_DIR} -n {o['namespace']} -f {HELM_VALUES_FILE}` prints what it
installs.

{verify_block(o, HELM_RELEASE, f'role={HELM_RELEASE}-role')}
## Worth knowing

{sizing_bullet(facts, o)}{location_bullet(facts, o)}{sa_bullet(o)}{sv_bullet(facts, o)}
{requests_bullet(facts, o)}
{_upgrade_bullet(o)}
{_ca_note(o, ca)}- `helm test {HELM_RELEASE} -n {o['namespace']}` runs BlazeMeter's
  check pod, which pulls `gcr.io/verdant-bulwark-278/cranehook`.
{ignored_block(o)}"""


def render(facts, o, ca):
    """The helm bundle as {filename: content}, profile.json aside."""
    validate(facts, o, ca)
    out = _chart_files()
    out[HELM_VALUES_FILE] = values_yaml(facts, o, ca)
    if o["use_secret"]:
        out[SECRET_FILE] = secret_yaml(facts, o)
    if ca and ca["mode"] == "inline":
        pem = o["ca_bundle"].strip() + "\n"
        out[f"{CHART_DIR}/{CA_FILE}"] = pem
        out[f"{CHART_DIR}/{AWS_CA_FILE}"] = pem
    if o["private_registry"]:
        out[MIRROR_SCRIPT_FILE] = mirror_script(facts, o)
    if separate_pools(o):
        out[NODEPOOLS_FILE] = nodepools_md(facts, o)
    out["README.md"] = _readme(facts, o, ca)
    return out

