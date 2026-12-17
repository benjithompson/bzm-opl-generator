"""The helm output format without the helm binary: the vendored helm-crane
chart, the values file written for it, the Secret, the README and the model of
the objects the chart installs. tests/helm_parity.py renders the chart and
holds it to that model.
"""

import json
import os
import pathlib
import sys

import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bzm_opl_gen import generate as gen  # noqa: E402
from bzm_opl_gen import (bundle_names, bundle_options,  # noqa: E402
                         render_helm, security_review)

from test_generate import FACTS  # noqa: E402

BASE = {"platform": "k8s", "ship_id": "bbb222", "namespace": "bzm-perf",
        "auth_token": "TOKEN", "output_format": "helm"}
PEM = ("-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIUQ\n"
       "-----END CERTIFICATE-----")


def _gen(**over):
    return gen.generate(FACTS, {**BASE, **over})


def _values(**over):
    files = _gen(**over)
    return yaml.safe_load(files[bundle_names.HELM_VALUES_FILE]), files


# -- the files ------------------------------------------------------------------

def test_the_chart_is_copied_unchanged():
    files = _gen()
    root = pathlib.Path(bundle_names.HELM_DIR)
    for path in root.rglob("*"):
        if path.is_file():
            rel = f"{bundle_names.CHART_DIR}/{path.relative_to(root)}"
            assert files[rel] == path.read_text(), rel


def test_the_chart_is_blazemeters_helm_crane():
    chart = yaml.safe_load(_gen()[bundle_names.HELM_CHART_FILE])
    assert chart["name"] == "helm-crane"
    assert chart["version"] == render_helm.chart_version()


def test_the_bundle_carries_values_a_secret_and_no_configmap():
    files = _gen()
    assert bundle_names.HELM_VALUES_FILE in files
    assert bundle_names.SECRET_FILE in files
    assert bundle_names.CONFIGMAP_FILE not in files
    assert bundle_names.DEPLOYMENT_FILE not in files


def test_preview_order_leads_with_the_values_file():
    order = gen.preview_order(_gen())
    assert order[0] == bundle_names.HELM_VALUES_FILE


def test_profile_round_trips_the_format(tmp_path):
    gen.write(_gen(), str(tmp_path))
    assert gen.load_profile(str(tmp_path))["output_format"] == "helm"


# -- credentials ----------------------------------------------------------------

def test_the_token_and_ids_come_from_the_secret_by_default():
    v, files = _values()
    assert v["env"] == {"fromSecret": {
        "enable": True, "secretName": bundle_names.SECRET_NAME,
        "authTokenKey": "AUTH_TOKEN", "harbourIdKey": "HARBOR_ID",
        "shipIdKey": "SHIP_ID"}}
    secret = yaml.safe_load(files[bundle_names.SECRET_FILE])
    assert secret["stringData"] == {"AUTH_TOKEN": "TOKEN",
                                    "HARBOR_ID": FACTS["harbor_id"],
                                    "SHIP_ID": "bbb222"}
    assert ": \"TOKEN\"" not in files[bundle_names.HELM_VALUES_FILE]


def test_without_a_secret_the_token_is_inline():
    v, files = _values(use_secret=False)
    assert v["env"] == {"authtoken": "TOKEN", "harbour_id": FACTS["harbor_id"],
                        "ship_id": "bbb222"}
    assert bundle_names.SECRET_FILE not in files


def test_a_regenerate_reads_the_token_back_from_either_file(tmp_path):
    for use_secret in (True, False):
        gen.write(_gen(use_secret=use_secret), str(tmp_path))
        assert gen.existing_auth_token(str(tmp_path)) == "TOKEN"


def test_a_blank_id_is_a_label_the_api_server_refuses():
    files = gen.generate({**FACTS, "harbor_id": ""}, BASE)
    v = yaml.safe_load(files[bundle_names.HELM_VALUES_FILE])
    assert v["labelsCrane"]["syntax"]["harbor_id"] == "<HARBOR_ID>"


# -- the agent --------------------------------------------------------------------

def test_crane_is_pinned_to_the_locations_version():
    v, _ = _values()
    repo, tag = FACTS["crane_image"].rsplit(":", 1)
    assert (v["imageOverride"]["craneImage"], v["imageOverride"]["tag"]) == (repo, tag)
    assert v["imageOverride"]["auto_update"] is False


def test_auto_update_is_carried_when_asked_for():
    v, files = _values(auto_update=True)
    assert v["imageOverride"]["auto_update"] is True
    assert "helm upgrade` fails" in files["README.md"]


def test_a_private_registry_carries_the_image_map():
    v, files = _values(private_registry="registry.example.com/bzm")
    images = v["imageOverride"]
    assert images["docker_registry"] == "registry.example.com/bzm"
    assert images["craneImage"] == "registry.example.com/bzm/crane"
    assert images["executorImages"]
    assert all(x.startswith("registry.example.com/bzm/")
               for x in images["executorImages"].values())
    assert bundle_names.MIRROR_SCRIPT_FILE in files


def test_the_public_registry_has_no_executor_overrides():
    v, _ = _values()
    assert v["imageOverride"]["executorImages"] == {}


def test_k8s_pins_crane_and_engines_to_a_uid():
    v, _ = _values()
    assert v["non_privilege_container"] == {"enable": True, "runAsUser": 1337,
                                            "runAsGroup": 1337}


def test_openshift_leaves_the_uid_to_the_scc():
    v, _ = _values(platform="openshift")
    assert v["non_privilege_container"] == {"enable": True, "runAsUser": None,
                                            "runAsGroup": None}


def test_cranes_pod_meets_the_restricted_standard():
    v, _ = _values()
    assert v["non_privilege_pod_crane"] == {"enable": True, "podSecurityContext": {
        "runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}}}


def test_restrict_engines_off_turns_the_chart_switch_off():
    v, _ = _values(restrict_engines=False)
    assert v["non_privilege_container"]["enable"] is False


def test_the_liveness_probe_waits_for_crane_to_start():
    v, _ = _values()
    assert v["probes"]["livenessProbe"]["initialDelaySeconds"] == \
        render_helm.LIVENESS_INITIAL_DELAY


# -- engines ---------------------------------------------------------------------

def test_engines_request_and_are_limited_to_2_cpu_8gi_by_default():
    v, _ = _values()
    assert v["resourcesExecutors"]["requests"] == {"CPU": "2", "MEM": 8192,
                                                   "storage": None}
    assert v["resourcesExecutors"]["limits"] == {"CPU": "2", "MEM": "8Gi",
                                                 "storage": None}


def test_a_larger_engine_keeps_requests_equal_to_limits():
    v, _ = _values(engine_cpu_limit="4", engine_mem_limit="16Gi")
    assert v["resourcesExecutors"]["requests"]["CPU"] == "4"
    assert v["resourcesExecutors"]["requests"]["MEM"] == 16384
    assert v["resourcesExecutors"]["limits"]["MEM"] == "16Gi"


@pytest.mark.parametrize("over", [{"engine_cpu_limit": "1"},
                                  {"engine_mem_limit": "4Gi"}])
def test_an_engine_below_the_minimum_is_refused(over):
    with pytest.raises(ValueError, match="below BlazeMeter's engine minimum"):
        _gen(**over)


def test_a_low_location_override_is_named_in_the_readme():
    files = gen.generate({**FACTS, "override_cpu": 1, "override_memory": 4096},
                         BASE)
    assert "overrideCPU` = 1" in files["README.md"]
    assert "overrideMemory` = 4096" in files["README.md"]


def test_engine_placement_is_carried_for_crane_and_engines_apart():
    v, _ = _values(node_selector={"pool": "a"},
                   engine_node_selector={"pool": "b"},
                   engine_tolerations=[{"key": "k", "operator": "Exists"}])
    assert v["nodeSelectorCrane"] == {"enable": True, "syntax": {"pool": "a"}}
    assert v["nodeSelectorExecutor"] == {"enable": True, "syntax": {"pool": "b"}}
    assert v["tolerationExecutors"]["syntax"] == [{"key": "k", "operator": "Exists"}]
    assert v["tolerationCrane"]["enable"] is False


def test_ephemeral_storage_reaches_the_engines():
    v, _ = _values(engine_ephemeral_request_mb=20000,
                   engine_ephemeral_limit_mb=60000)
    assert v["resourcesExecutors"]["requests"]["storage"] == 20000
    assert v["resourcesExecutors"]["limits"]["storage"] == 60000


# -- proxy, CA and service virtualization -------------------------------------------

def test_the_proxy_reaches_the_chart():
    v, _ = _values(proxy={"https": "http://proxy:3128", "no_proxy": "a.local"})
    assert v["proxy"]["enable"] is True
    # Pre-quoted: the chart writes these values unquoted.
    assert json.loads(v["proxy"]["https_path"]) == "http://proxy:3128"
    assert "a.local" in v["proxy"]["no_proxy"]


def test_an_inline_ca_is_written_under_names_the_chart_keeps():
    v, files = _values(ca_bundle=PEM)
    assert v["ca_bundle"]["request_ca_bundle"] == render_helm.CA_FILE
    assert v["ca_bundle"]["aws_ca_bundle"] == render_helm.AWS_CA_FILE
    for name in (render_helm.CA_FILE, render_helm.AWS_CA_FILE):
        assert files[f"{bundle_names.CHART_DIR}/{name}"].startswith("-----BEGIN")
    ignored = files[f"{bundle_names.CHART_DIR}/.helmignore"].split()
    assert not any(name.endswith(pat.lstrip("*")) for pat in ignored
                   for name in (render_helm.CA_FILE, render_helm.AWS_CA_FILE))


@pytest.mark.parametrize("over", [{"ca_existing_configmap": "trust"},
                                  {"platform": "openshift",
                                   "openshift_cluster": True,
                                   "ca_openshift_inject": True}])
def test_a_ca_configmap_the_chart_cannot_build_is_refused(over):
    with pytest.raises(ValueError, match="helm-crane chart builds its CA"):
        _gen(**over)


def _sv_facts():
    return {**FACTS, "func_ids": ["mockServices"]}


def test_nginx_service_virtualization_reaches_the_chart():
    files = gen.generate(_sv_facts(), {**BASE, "sv_ingress": "nginx",
                                       "sv_subdomain": "sv.example.com",
                                       "sv_tls_secret": "wild"})
    v = yaml.safe_load(files[bundle_names.HELM_VALUES_FILE])
    assert v["service_virtualization"] == {
        "enable": True, "ingressType": "nginx", "credentialName": "wild",
        "web_expose_subdomain": "sv.example.com"}


def test_a_backend_the_chart_lacks_is_refused():
    with pytest.raises(ValueError, match="nginx or istio only"):
        gen.generate(_sv_facts(), {**BASE, "sv_ingress": "contour",
                                   "sv_subdomain": "sv.example.com",
                                   "sv_tls_secret": "wild"})


def test_a_format_never_refuses_what_it_says_it_ignores():
    ignored = bundle_options.IGNORED_BY_FORMAT["helm"]
    for key in ("extra_env", "cluster_rbac", "service_type",
                "crane_ephemeral_storage"):
        assert key in ignored
    files = _gen(extra_env={"PREFERRED_INTERFACE": "eth1"},
                 crane_ephemeral_storage="2Gi", service_type="NODEPORT")
    assert "extra_env" in files["README.md"]
    assert "PREFERRED_INTERFACE" not in files[bundle_names.HELM_VALUES_FILE]


# -- README and review ----------------------------------------------------------

def test_the_readme_installs_the_secret_then_the_chart():
    readme = _gen()["README.md"]
    secret = readme.index(f"apply -f {bundle_names.SECRET_FILE}")
    install = readme.index(f"helm install {bundle_names.HELM_RELEASE} "
                           f"./{bundle_names.CHART_DIR}")
    assert secret < install
    assert f"-f {bundle_names.HELM_VALUES_FILE}" in readme


def test_the_readme_checks_the_pod_by_the_charts_labels():
    # The chart names the Deployment after the release and labels the pod
    # role=<release>-role.
    readme = _gen()["README.md"]
    assert f"rollout status deploy/{bundle_names.HELM_RELEASE}" in readme
    assert f"logs -l role={bundle_names.HELM_RELEASE}-role" in readme


def test_a_pull_secret_gets_a_service_account_the_chart_does_not_create():
    v, files = _values(pull_secret="regcred",
                       private_registry="registry.example.com/bzm")
    assert v["deployment"]["serviceAccount"]["create"] is False
    assert "create serviceaccount crane" in files["README.md"]
    assert '"imagePullSecrets":[{"name":"regcred"}]' in files["README.md"]


def test_the_review_reads_the_charts_rbac():
    review = _gen()[bundle_names.REVIEW_FILE]
    assert "createcollection" in review
    assert "always creates it" in review


def test_the_model_carries_the_engine_variables_the_chart_sets():
    model = render_helm.objects(FACTS, {**bundle_options.DEFAULT_OPTIONS,
                                        **BASE}, None)
    dep = model[bundle_names.DEPLOYMENT_FILE]
    for key in ("INHERIT_RUNNING_USER_AND_GROUP", "KUBERNETES_RESOURCES_DEFAULT_CPU",
                "KUBERNETES_RESOURCES_LIMITS_MEMORY"):
        assert security_review.agent_var_line(model, key), key
    assert "secretKeyRef" not in dep


def test_json_values_survive_a_yaml_round_trip():
    v, _ = _values(engine_tolerations=[{"key": "spot", "operator": "Exists",
                                         "effect": "NoSchedule"}])
    assert json.loads(json.dumps(v["tolerationExecutors"]["syntax"]))[0]["key"] == "spot"
