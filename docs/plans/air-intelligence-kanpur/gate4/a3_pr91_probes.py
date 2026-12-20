"""Review probes for PR #91 (not part of the PR). Each test asserts the CURRENT (defective) behaviour."""
import pytest
from conftest import TOKENS, HOME_ISS
from test_component_uninstall import _install, _seed_automations, _live, CID

TOKENS["kmc_admin"] = {"iss": HOME_ISS, "tenant": "kmc", "sub": "kanpur-admin", "roles": ["platform.tenant-admin"]}
TOKENS["kmc_platadmin"] = {"iss": HOME_ISS, "tenant": "kmc", "sub": "ops", "roles": ["platform.admin"]}
TOKENS["kmc_svc"] = {"iss": HOME_ISS, "tenant": "kmc", "sub": "svc/anything", "roles": ["platform.service"]}


def test_P1_partial_failure_loses_audit_and_disabled_list(app_module, client, auth, monkeypatch):
    _install(app_module); _seed_automations(app_module)
    real_put, n = app_module.REG.put, {"c": 0}
    def flaky(id_, obj, *a, **k):
        if obj.get("schema") == "platform.subscription":
            raise RuntimeError("registry write failed")
        return real_put(id_, obj, *a, **k)
    monkeypatch.setattr(app_module.REG, "put", flaky)
    c = __import__("fastapi.testclient", fromlist=["TestClient"]).TestClient(app_module.app, raise_server_exceptions=False)
    r = c.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    assert r.status_code == 500
    assert f"{CID}@kmc" not in app_module.INSTALLED            # committed
    assert f"{CID}@kmc" not in app_module.UNINSTALLED           # NO audit
    assert _live(app_module, "ds:kmc:platform/schedule/router")["enabled"] is False   # committed
    monkeypatch.setattr(app_module.REG, "put", real_put)
    r = client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    assert r.json()["complete"] is True and r.json()["was_installed"] is False
    a = app_module.UNINSTALLED[f"{CID}@kmc"]
    assert a["version"] is None and a["certificate"] is None   # what was installed is lost
    assert a["disabled_automations"] == ["ds:kmc:platform/subscription/rec-to-router"]   # schedule missing → never re-enabled


def test_P2_no_event_for_disabled_subscription(app_module, client, auth):
    _install(app_module); _seed_automations(app_module)
    client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    evs = [v.object for v in app_module.REG._versions if v.object.get("schema") == "platform.event"]
    assert not any(e.get("subject_schema") == "platform.subscription" for e in evs)   # automation never reloads
    lc = [e for e in evs if e.get("subject_schema") == "platform.component_lifecycle"]
    assert lc and _live(app_module, lc[0]["subject"]) is None   # event points at an object that was never written


def test_P3_complete_true_when_network_not_configured(app_module, client, auth):
    _install(app_module)
    assert app_module.NETWORK_URL in (None, "")
    r = client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    assert r.json()["complete"] is True and r.json()["grants"]["revoked"] == []   # grants never revoked


@pytest.mark.parametrize("who", ["kmc_platadmin", "kmc_svc"])
def test_P4_roles_the_network_would_refuse_still_pass_kernel(app_module, client, auth, who):
    _install(app_module)
    r = client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr(who))
    assert r.status_code == 200 and f"{CID}@kmc" not in app_module.INSTALLED


def test_P5_never_installed_id_writes_audit_and_event(app_module, client, auth):
    r = client.post("/v1/components/uninstall", json={"component_id": "ds:anything:made/up"}, headers=auth.hdr("kmc_admin"))
    assert r.status_code == 200 and "ds:anything:made/up@kmc" in app_module.UNINSTALLED


def test_P6_reinstall_race_resurrects_revoked_token(app_module, client, auth):
    """Emulates _install_one interleaved with uninstall: install reads the old token, uninstall runs, install writes."""
    _install(app_module, token="old-token")
    ikey = f"{CID}@kmc"
    tok = app_module._mint_run_token("run", (app_module.INSTALLED.get(ikey) or {}).get("run_token"))   # install step 1
    client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    app_module.RUN_TOKENS[tok] = {"component_id": CID, "tenant": "kmc", "capabilities": []}           # install step 2
    app_module.INSTALLED[ikey] = {"component_id": CID, "tenant": "kmc", "run_token": tok}
    assert tok == "old-token" and app_module._run_spec("old-token") is not None                      # revoked token live again


def test_P7_bundle_members_survive(app_module, client, auth):
    _install(app_module)
    m = "ds:airawat:skill/member"
    app_module.RUN_TOKENS["run-member"] = {"component_id": m, "tenant": "kmc", "capabilities": []}
    app_module.INSTALLED[f"{m}@kmc"] = {"component_id": m, "tenant": "kmc", "run_token": "run-member"}
    client.post("/v1/components/uninstall", json={"component_id": CID}, headers=auth.hdr("kmc_admin"))
    assert app_module._run_spec("run-member") is not None
