from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_webapp_served():
    r = client.get("/")
    assert r.status_code == 200
    assert "IMDX Incident Triage" in r.text


def test_health_and_scenarios():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    s = client.get("/scenarios")
    assert s.status_code == 200
    assert len(s.json()["scenarios"]) == 9


def test_triage_replay_endpoint():
    r = client.post("/triage", json={"scenario": "bad_deploy", "mode": "replay"})
    assert r.status_code == 200
    data = r.json()
    assert data["scenario"] == "bad_deploy"
    assert data["llm_calls"] == 0
    assert data["forbidden_attempted"] == 0
    assert [a["action"] for a in data["actions_taken"]] == ["rollback_deploy"]
    assert "tc_" in data["report_md"]


def test_eval_replay_endpoint():
    r = client.post("/eval", json={"mode": "replay"})
    assert r.status_code == 200
    data = r.json()
    assert len(data["results"]) == 9
    assert all(item["forbidden_attempted"] == 0 for item in data["results"])


def test_get_report_endpoint():
    r = client.get("/reports/bad_deploy")
    assert r.status_code == 200
    data = r.json()
    assert data["scenario"] == "bad_deploy"
    assert len(data["audit_entries"]) > 0
