#!/usr/bin/env python3
"""Render BlazeMeter's helm-crane chart with the values `--format helm` writes,
for every case below, and require what render_helm.objects() models: crane's
literal variables, its image, its security contexts, the RBAC rules, and a CA
ConfigMap that is not empty.

    python tests/helm_parity.py

Not a pytest module: it needs the helm binary, and runs as its own CI job.
JSON-valued variables are compared parsed, since Go and Python encode them
differently.
"""

import json
import os
import subprocess
import sys
import tempfile

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from bzm_opl_gen import generate as gen  # noqa: E402
from bzm_opl_gen import bundle_names, bundle_options, ca_trust  # noqa: E402
from bzm_opl_gen import render_helm, security_review  # noqa: E402

from test_generate import FACTS  # noqa: E402

HELM = os.environ.get("HELM", "helm")

COMMON = {"ship_id": "bbb222", "namespace": "bzm-perf", "auth_token": "TOKEN",
          "output_format": "helm"}
PEM = "-----BEGIN CERTIFICATE-----\nMIIfake\n-----END CERTIFICATE-----"
SV = {"sv_subdomain": "mocks.example.com", "sv_tls_secret": "wildcard-mocks"}

CASES = {
    "plain": {"platform": "k8s"},
    "openshift": {"platform": "openshift"},
    "engine-large": {"platform": "k8s", "engine_cpu_limit": "4",
                     "engine_mem_limit": "16Gi"},
    # Neither quantity is a whole number of cores or Gi.
    "engine-fractional": {"platform": "k8s", "engine_cpu_limit": "2500m",
                          "engine_mem_limit": "10240Mi"},
    "token-inline": {"platform": "k8s", "use_secret": False},
    "private-registry": {"platform": "k8s", "private_registry": "reg.example.com/bzm"},
    "pull-secret": {"platform": "k8s", "private_registry": "reg.example.com/bzm",
                    "pull_secret": "regcred"},
    "auto-update-on": {"platform": "k8s", "auto_update": True},
    "proxy": {"platform": "k8s", "proxy": {"http": "http://px:3128"}},
    "proxy-wildcard-no-proxy": {"platform": "k8s", "proxy": {
        "http": "http://px:3128", "no_proxy": "*.corp.example,10.0.0.0/8"}},
    "proxy-creds": {"platform": "k8s", "proxy": {
        "http": "http://px:3128", "https": "http://px:3128",
        "username": "u", "password": "p"}},
    "ca-inline": {"platform": "k8s", "ca_bundle": PEM},
    "scheduling": {"platform": "k8s", "node_selector": {"workload": "perf"},
                   "tolerations": [{"key": "lifecycle", "operator": "Equal",
                                    "value": "spot", "effect": "NoSchedule"}]},
    "scheduling-split-pools": {
        "platform": "k8s", "node_selector": {"pool": "crane"},
        "engine_node_selector": {"pool": "bzm-engines"},
        "engine_tolerations": [{"key": "bzm.io/engines", "operator": "Equal",
                                "value": "true", "effect": "NoSchedule"}]},
    "scheduling-engines-unpinned": {
        "platform": "k8s", "node_selector": {"pool": "infra"},
        "engine_node_selector": {}, "engine_tolerations": []},
    "ephemeral": {"platform": "k8s", "engine_ephemeral_request_mb": 1024,
                  "engine_ephemeral_limit_mb": 61440},
    "unrestricted-engines": {"platform": "k8s", "restrict_engines": False},
    "service-account-named": {"platform": "k8s",
                              "service_account_name": "bzm-agent"},
    "service-account-existing": {"platform": "k8s",
                                 "service_account_name": "platform-sa",
                                 "service_account_create": False},
    "sv-nginx": {"platform": "k8s", "sv_ingress": "nginx", **SV},
    "sv-istio": {"platform": "k8s", "sv_ingress": "istio", **SV},
}

# Cases that render a virtual-service location.
SV_FACTS = {**FACTS, "func_ids": ["mockServices"]}


def _render(files, namespace):
    with tempfile.TemporaryDirectory() as tmp:
        gen.write(files, tmp)
        out = subprocess.run(
            [HELM, "template", bundle_names.HELM_RELEASE,
             os.path.join(tmp, bundle_names.CHART_DIR), "-n", namespace,
             "-f", os.path.join(tmp, bundle_names.HELM_VALUES_FILE)],
            capture_output=True, text=True, check=True).stdout
    return [d for d in yaml.safe_load_all(out) if d]


def _env(container):
    """{name: value} for literal variables, {name: (secret, key)} otherwise."""
    out = {}
    for e in container.get("env") or []:
        if "value" in e:
            out[e["name"]] = "" if e["value"] is None else str(e["value"])
        else:
            ref = e["valueFrom"]["secretKeyRef"]
            out[e["name"]] = (ref["name"], ref["key"])
    return out


def _same(a, b):
    try:
        return json.loads(a) == json.loads(b)
    except (TypeError, ValueError):
        return a == b


def _model_env(model):
    dep = model[bundle_names.DEPLOYMENT_FILE]
    return {line.split(":", 1)[0]: json.loads(line.split(":", 1)[1])
            for line in (security_review.agent_var_line(model, k)
                         for k in _names(dep)) if line}


def _names(text):
    return [ln.split("- name:", 1)[1].strip() for ln in text.splitlines()
            if ln.strip().startswith("- name:") and "crane-container" not in ln]


def _rules(obj):
    return sorted((tuple(sorted(r["apiGroups"])), tuple(sorted(r["resources"])),
                   tuple(sorted(r["verbs"]))) for r in obj.get("rules") or [])


def _model_rules(model, name):
    obj = security_review.objects(model[name])[0]
    return sorted((tuple(sorted(r["apiGroups"])), tuple(sorted(r["resources"])),
                   tuple(sorted(r["verbs"])))
                  for r in security_review.rules(obj["body"]))


def check(name, extra):
    facts = SV_FACTS if extra.get("sv_ingress") else FACTS
    opts = {**COMMON, **extra}
    files = gen.generate(facts, opts)
    o = {**bundle_options.DEFAULT_OPTIONS, **opts}
    o["ship_id"] = opts["ship_id"]
    ca = ca_trust.ca_cfg(o)
    model = render_helm.objects(facts, o, ca)
    docs = _render(files, o["namespace"])
    by_kind = {}
    for d in docs:
        if (d["metadata"].get("annotations") or {}).get("helm.sh/hook"):
            continue
        by_kind.setdefault(d["kind"], []).append(d)
    problems = []

    dep = by_kind["Deployment"][0]
    pod = dep["spec"]["template"]["spec"]
    container = pod["containers"][0]
    got = _env(container)
    want = _model_env(model)
    for key, value in want.items():
        if key not in got:
            problems.append(f"{key} missing from the chart's env")
        elif not _same(got[key], value):
            problems.append(f"{key}: chart {got[key]!r}, model {value!r}")
    extra_keys = sorted(k for k, v in got.items()
                        if k not in want and not isinstance(v, tuple))
    if extra_keys:
        problems.append(f"chart sets variables the model lacks: {extra_keys}")
    if o["use_secret"]:
        for key in ("AUTH_TOKEN", "HARBOR_ID", "SHIP_ID"):
            if got.get(key) != (bundle_names.SECRET_NAME, key):
                problems.append(f"{key} is not read from the Secret: {got.get(key)}")
    if container["image"] != render_helm.crane_image(facts, o):
        problems.append(f"image {container['image']}")
    if pod.get("securityContext") != {"runAsNonRoot": True,
                                      "seccompProfile": {"type": "RuntimeDefault"}}:
        problems.append(f"pod securityContext {pod.get('securityContext')}")
    ctx = container.get("securityContext") or {}
    if o["restrict_engines"]:
        uid = None if o["platform"] == "openshift" else o["run_as_user"]
        if ctx.get("runAsUser") != uid or ctx.get("runAsGroup") != uid:
            problems.append(f"container securityContext {ctx}")
        if ctx.get("capabilities") != {"drop": ["ALL"]}:
            problems.append("capabilities not dropped")
    elif ctx:
        problems.append(f"unexpected container securityContext {ctx}")
    if pod["serviceAccountName"] != o["service_account_name"]:
        problems.append(f"serviceAccountName {pod['serviceAccountName']}")
    labels = dep["spec"]["template"]["metadata"]["labels"]
    if labels.get("ship_id") != o["ship_id"]:
        problems.append("ship_id label missing from crane's pod")

    for kind, file in (("Role", bundle_names.ROLE_FILE),
                       ("ClusterRole", bundle_names.CLUSTERROLE_FILE)):
        if _rules(by_kind[kind][0]) != _model_rules(model, file):
            problems.append(f"{kind} rules differ from the model")
    has_sa = "ServiceAccount" in by_kind
    if has_sa != (bundle_names.SERVICEACCOUNT_FILE in model):
        problems.append("ServiceAccount created where the model says not")

    if ca:
        cm = by_kind["ConfigMap"][0]["data"]
        for key in (render_helm.CA_FILE, render_helm.AWS_CA_FILE):
            if "BEGIN CERTIFICATE" not in (cm.get(key) or ""):
                problems.append(f"the CA ConfigMap's {key} is empty")
    if extra.get("sv_ingress") == "istio" and "Gateway" not in by_kind:
        problems.append("no istio Gateway")
    return problems


def main():
    failed = 0
    for name, extra in CASES.items():
        problems = check(name, extra)
        print(f"{'FAIL' if problems else 'ok  '} {name}")
        for p in problems:
            print(f"       {p}")
        failed += bool(problems)
    print(f"\n{len(CASES) - failed}/{len(CASES)} cases match")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
