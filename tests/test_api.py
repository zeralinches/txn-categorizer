import json


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "model_version": "stub-0"}


def test_version(client):
    r = client.get("/version")
    assert r.status_code == 200
    assert r.json()["model_version"] == "stub-0"


def test_predict_success(client, spy):
    r = client.post("/predict", json={"text": "CITYMOBIL TAXI MOSCOW"})
    assert r.status_code == 200
    body = r.json()
    assert body["category"] == "transport"
    assert body["model_version"] == "stub-0"
    assert len(body["request_id"]) == 32
    assert r.headers["X-Request-ID"] == body["request_id"]
    assert spy.calls == 1


def test_request_id_is_propagated(client):
    r = client.post("/predict", json={"text": "TAXI"}, headers={"X-Request-ID": "abc-123"})
    assert r.json()["request_id"] == "abc-123"


def test_empty_input_does_not_call_model(client, spy):
    r = client.post("/predict", json={"text": "   "})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "empty_input"
    assert spy.calls == 0


def test_no_letters(client, spy):
    r = client.post("/predict", json={"text": "12345.00 *** 0000"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "no_letters"
    assert spy.calls == 0


def test_too_long(client, spy):
    r = client.post("/predict", json={"text": "OZON " * 50})
    assert r.status_code == 422 and r.json()["error"]["code"] == "too_long"
    r = client.post("/predict", json={"text": "A" * 5000})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
    assert spy.calls == 0


def test_bad_schema(client):
    for payload in [{}, {"text": 123}, {"txt": "OZON"}]:
        r = client.post("/predict", json=payload)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "bad_schema"
    r = client.post("/predict", content=b"not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_internal_error_is_controlled(broken_client):
    r = broken_client.post("/predict", json={"text": "OZON"})
    assert r.status_code == 500
    body = r.json()
    assert body["error"]["code"] == "internal_error"
    assert "secret internals" not in r.text and "Traceback" not in r.text


def test_request_log_has_version_and_no_raw_text(client):
    secret = "PEREVOD IVANOV IVAN 4276 1234 5678 9012"
    client.post("/predict", json={"text": secret})
    client.post("/predict", json={"text": ""})
    lines = [json.loads(x) for x in client.log_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    for rec in lines:
        assert rec["request_id"] and rec["model_version"] == "stub-0" and "latency_ms" in rec
    assert lines[0]["status"] == "ok" and lines[1]["error_code"] == "empty_input"
    raw = client.log_path.read_text(encoding="utf-8")
    assert "IVANOV" not in raw and "4276" not in raw
