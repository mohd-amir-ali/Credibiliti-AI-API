import base64
import json
import math
import sqlite3
import time
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from backend.accounts import COOKIE, MAX_DOCUMENT
from backend.main import create_app
from backend.research import MODEL

WRITE = {"X-Credibiliti-Request": "workspace"}
CREDS = {"username": "Borrower_1", "password": "correct horse battery local"}
APPLICATION = dict(monthly_income_inr=65000, monthly_debt_inr=5000, loan_amount_inr=500000,
                   loan_term_months=36, interest_rate_apr=10, credit_score=740,
                   revolving_utilization_pct=20, employment_years=3, delinquencies_24m=0)
PDF = b"%PDF-1.4\n% private fictional document marker\n%%EOF"


def local_app(**options):
    return create_app(api_key="", production=False, **options)


def document(content=PDF):
    return {"filename": "Private sample.pdf", "content_base64": base64.b64encode(content).decode()}


def test_private_workflow_across_sessions_and_restart(tmp_path, monkeypatch):
    directory = tmp_path / "persistent"
    monkeypatch.delenv("CREDIBILITI_STORAGE_KEY")
    record = "/v2/assessments/" + str(uuid4())
    with TestClient(local_app(data_dir=directory), headers=WRITE) as first:
        assert first.get("/v2/assessments").status_code == 401
        response = first.post("/v2/auth/register", json=CREDS)
        assert response.status_code == 201 and response.json()["username"] == "borrower_1"
        assert "HttpOnly" in response.headers["set-cookie"] and "samesite=strict" in response.headers["set-cookie"].lower()
        token = first.cookies.get(COOKIE)
        assert first.put(record, json=APPLICATION).status_code == 200
        assert first.put(record, json=APPLICATION).status_code == 200
        assert first.put(record, json=APPLICATION | {"credit_score": 721}).status_code == 409
        expected = first.post("/v1/eligibility", json=APPLICATION).json()
        assert first.get(record).json()["assessment"] == expected
        upload = first.post("/v2/documents", json=document())
        assert upload.status_code == 201
        file_url = "/v2/documents/" + upload.json()["id"]
        assert first.get(file_url).content == PDF
        assert first.post("/v2/auth/logout", json={}).status_code == 200
        assert first.get("/v2/auth/me", headers={"cookie": COOKIE+"="+token}).status_code == 401
    db_path = directory / "workspace.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        stored = db.execute("SELECT * FROM users").fetchone()
        assert len(stored["salt"]) == 16 and len(stored["digest"]) == 32
        encrypted = db.execute("SELECT payload FROM assessments").fetchone()[0]
        assert b"credit_score" not in encrypted
        stored_file = db.execute("SELECT name,payload FROM documents").fetchone()
        assert b"Private sample.pdf" not in stored_file["name"] and PDF not in stored_file["payload"]
    assert directory.joinpath("local.key").stat().st_mode & 0o777 == 0o600
    with TestClient(local_app(data_dir=directory), headers=WRITE) as client:
        assert client.post("/v2/auth/register", json=CREDS | {"username": "Borrower_2"}).status_code == 201
        assert client.get("/v2/assessments").json() == client.get("/v2/documents").json() == []
        for path in (record, file_url):
            assert client.get(path).status_code == client.delete(path).status_code == 404
        assert client.post("/v2/auth/login", json=CREDS | {"password": "incorrect password"}).status_code == 401
        assert client.post("/v2/auth/login", json=CREDS).status_code == 200
        assert len(client.get("/v2/assessments").json()) == 1
        assert client.get(record).json()["assessment"] == expected
        assert client.get(file_url).content == PDF
        assert client.get("/v2/documents").json()[0]["filename"] == "Private sample.pdf"
        for path in (record, file_url):
            assert client.delete(path).status_code == 204
            assert client.get(path).status_code == 404
        with sqlite3.connect(db_path) as db:
            db.execute("UPDATE sessions SET expires=?", (int(time.time())-1,))
        assert client.get("/v2/auth/me").status_code == 401
    monkeypatch.setenv("CREDIBILITI_STORAGE_KEY", Fernet.generate_key().decode())
    with pytest.raises(RuntimeError, match="does not match"), TestClient(local_app(data_dir=directory)):
        pass


def test_access_configuration_and_upload_limits(monkeypatch):
    key = "development-integration-" + "a" * 32
    with TestClient(create_app(api_key=key, production=True), base_url="https://testserver") as client:
        assert client.post("/v2/auth/register", headers=WRITE, json=CREDS).status_code == 401
        client.headers["X-API-Key"] = key
        assert client.post("/v2/auth/register", json=CREDS).status_code == 403
        client.headers.update(WRITE)
        assert client.post("/v2/auth/register", headers={"Origin": "https://other.example"}, json=CREDS).status_code == 403
        result = client.post("/v2/auth/register", headers={"Origin": "https://testserver"}, json=CREDS)
        assert result.status_code == 201 and "Secure" in result.headers["set-cookie"]
        assert client.get("/v2/auth/me").status_code == 200
        assert client.post("/v2/auth/register", json=CREDS).status_code == 409
        assert client.post("/v2/documents", json=document(b"plain text")).status_code == 422
        assert client.post("/v2/documents", json=document() | {"filename": "../sample.pdf"}).status_code == 422
        assert client.post("/v2/documents", json=document() | {"content_base64": "!!!!"}).status_code == 422
        large_pdf = b"%PDF-1.4\n" + bytes(70_000) + b"%%EOF"
        assert client.post("/v2/documents", json=document(large_pdf)).status_code == 201
        assert client.post("/v2/documents", json=document(bytes(MAX_DOCUMENT+5000))).status_code == 413
        for _ in range(9):
            assert client.post("/v2/documents", json=document()).status_code == 201
        assert client.post("/v2/documents", json=document()).status_code == 409
    monkeypatch.delenv("CREDIBILITI_STORAGE_KEY")
    with pytest.raises(RuntimeError, match="STORAGE_KEY"), TestClient(create_app(api_key=key, production=True)):
        pass


@pytest.mark.parametrize("delays", [(0,0,0), (1,0,2), (3,3,4)])
def test_trained_model_shap_reconstructs_independent_score(delays):
    inputs = dict(zip(MODEL["features"], delays))
    with TestClient(local_app()) as client:
        result = client.post("/v2/research/explain", json=inputs).json()
        assert result["evaluation"]["train_rows"] == 24000
        assert result["evaluation"]["test_rows"] == 6000
        assert result["evaluation"]["roc_auc"] > .7
        shap = result["shap"]
        independent_score = MODEL["intercept"] + sum(w*x for w,x in zip(MODEL["weights"], delays))
        assert shap["base_value"] + sum(shap["values"].values()) == pytest.approx(independent_score)
        assert result["probability"] == pytest.approx(1 / (1 + math.exp(-independent_score)))
        assert client.post("/v2/research/explain", json=inputs | {"latest_delay":4}).status_code == 422
        assert client.post("/v2/research/explain", json=inputs | {"identity":"test"}).status_code == 422


def test_roles_review_queue_and_encrypted_names(tmp_path):
    directory = tmp_path / "roles"
    directory.mkdir()
    with sqlite3.connect(directory / "workspace.sqlite3") as db:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, digest BLOB NOT NULL)")
        db.execute("INSERT INTO users VALUES(1,'legacy',X'00',X'00')")
    with TestClient(local_app(data_dir=directory), headers=WRITE) as client:
        with sqlite3.connect(directory / "workspace.sqlite3") as db:
            assert db.execute("SELECT role FROM users WHERE id=1").fetchone() == ("client",)
        record = "/v2/assessments/" + str(uuid4())
        assert client.post("/v2/auth/register", json=CREDS).json()["role"] == "client"
        assert client.put(record, json=APPLICATION).is_success
        assert client.put(record+"/name", json={"name": "  Renovation  "}).json()["name"] == "Renovation"
        assert client.put(record+"/name", json={"name": "  "}).status_code == 422
        assert client.put(record, json=APPLICATION).is_success
        assert client.get("/v2/assessments").json()[0]["name"] == "Renovation"
        assert client.get("/v2/bank/reviews").status_code == 403
        reviewer = CREDS | {"username": "practice", "role": "bank"}
        assert client.post("/v2/auth/register", json=reviewer).status_code == 201
        assert client.get("/v2/auth/me").json()["role"] == "bank"
        for path in ("/v2/documents", "/v2/assessments", record):
            assert client.get(path).status_code == 403
        assert client.put(record+"/name", json={"name":"Other"}).status_code == 403
        assert client.put("/v2/bank/reviews/unlisted", json={}).status_code == 404
        for _ in range(2):
            assert client.put("/v2/bank/reviews/renovation", json={}).is_success
        assert client.get("/v2/bank/reviews").json() == ["renovation"]
        assert client.post("/v2/auth/login", json=reviewer | {"role":"client"}).status_code == 401
        assert client.post("/v2/auth/register", json=reviewer | {"username":"second_review"}).is_success
        assert client.get("/v2/bank/reviews").json() == []
        assert client.post("/v2/auth/login", json=reviewer).is_success
        assert client.get("/v2/bank/reviews").json() == ["renovation"]
        assert client.post("/v2/auth/login", json=CREDS).is_success
        assert client.get(record).json()["name"] == "Renovation"
