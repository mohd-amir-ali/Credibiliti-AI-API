"""Local borrower accounts, revocable sessions and encrypted, owner-scoped records."""
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field, SecretStr

from .products import Completion, complete, example_cases
from .demo import case_gallery
from .engine import evaluate
from .models import Application, StrictModel

COOKIE = "credibiliti_session"
SESSION_SECONDS = 8 * 3600
MAX_DOCUMENT = 2 * 1024 * 1024
DOCUMENT_BODY_LIMIT = 4 * ((MAX_DOCUMENT + 2) // 3) + 2048
PASSWORD_SLOTS = BoundedSemaphore(2)


class SaveProduct(Completion):
    source: Literal["personal", "fictional"] = "personal"
    previous_id: str | None = Field(None, pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")


class Worksheet(StrictModel):
    status: Literal["in_progress", "needs_clarification", "reviewed"]
    notes: dict[str, str] = Field(max_length=12)


class Credentials(StrictModel):
    role: Literal["client", "bank"] = "client"
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    password: SecretStr = Field(min_length=12, max_length=128)


class AssessmentName(StrictModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Document(StrictModel):
    filename: str = Field(min_length=1, max_length=100)
    content_base64: str = Field(min_length=1, max_length=4 * ((MAX_DOCUMENT + 2) // 3))


def default_directory():
    if sys.platform == "darwin":
        parent = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        parent = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        parent = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return parent / "Credibiliti-AI-API"


class Store:
    def __init__(self, directory, production):
        self.directory = Path(directory)
        self.production = production

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.directory / "workspace.sqlite3", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def initialize(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        key = os.getenv("CREDIBILITI_STORAGE_KEY")
        if self.production and not key:
            raise RuntimeError("Set CREDIBILITI_STORAGE_KEY before starting in production.")
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, verifier BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, digest BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS worksheets (
                    owner INTEGER NOT NULL REFERENCES users(id), case_id TEXT NOT NULL, status TEXT NOT NULL,
                    notes BLOB NOT NULL, PRIMARY KEY(owner, case_id));
                CREATE TABLE IF NOT EXISTS reviewed_cases (
                    owner INTEGER NOT NULL REFERENCES users(id), case_id TEXT NOT NULL, PRIMARY KEY(owner,case_id));
                CREATE TABLE IF NOT EXISTS sessions (
                    token BLOB PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS assessments (
                    owner INTEGER NOT NULL REFERENCES users(id), id TEXT NOT NULL, created INTEGER NOT NULL,
                    payload BLOB NOT NULL, PRIMARY KEY(owner,id));
                CREATE TABLE IF NOT EXISTS documents (
                    owner INTEGER NOT NULL REFERENCES users(id), id TEXT NOT NULL, created INTEGER NOT NULL,
                    name BLOB NOT NULL, payload BLOB NOT NULL, bytes INTEGER NOT NULL, PRIMARY KEY(owner,id));
            """)
            db.execute("BEGIN IMMEDIATE")
            if "role" not in {row["name"] for row in db.execute("PRAGMA table_info(users)")}:
                db.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'client'")
            verifier = db.execute("SELECT verifier FROM settings WHERE id=1").fetchone()
            if not key:
                key_path = self.directory / "local.key"
                if not key_path.exists() and verifier is None:
                    with os.fdopen(os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
                        out.write(Fernet.generate_key())
                key = key_path.read_bytes().strip()
            self.cipher = Fernet(key)
            if verifier is None:
                db.execute("INSERT INTO settings VALUES(1,?)", (self.cipher.encrypt(b"credibiliti-v2"),))
            else:
                try:
                    self.cipher.decrypt(verifier[0])
                except InvalidToken as error:
                    raise RuntimeError("The storage key does not match the existing workspace.") from error


def password_digest(password, salt):
    if not PASSWORD_SLOTS.acquire(blocking=False):
        raise HTTPException(429, "Sign-in is busy. Try again shortly.")
    try:
        return hashlib.scrypt(password.get_secret_value().encode(), salt=salt, n=2**17, r=8, p=1,
                              dklen=32, maxmem=256 * 1024 * 1024)
    finally:
        PASSWORD_SLOTS.release()


def token_hash(value):
    return hashlib.sha256(value.encode()).digest()


def account_routes(store, authorize):
    # A custom header on all private mutations prevents cross-site form submissions.
    def same_origin(request: Request):
        if request.method in {"GET", "HEAD"}:
            return
        origin = request.headers.get("origin")
        # TLS may terminate at a trusted proxy, so use the configured external origin there.
        allowed = os.getenv("CREDIBILITI_ORIGIN") or str(request.base_url).rstrip("/")
        if (request.headers.get("x-credibiliti-request") != "workspace" or
                (origin is not None and origin != allowed) or
                request.headers.get("sec-fetch-site") == "cross-site"):
            raise HTTPException(403, "Open the workspace on its own origin.")

    router = APIRouter(prefix="/v2", dependencies=[Depends(authorize), Depends(same_origin)])

    def identity(request: Request):
        with store.connect() as db:
            row = db.execute("""SELECT users.id,username,role FROM users JOIN sessions ON users.id=sessions.owner
                                WHERE token=? AND expires>?""",
                             (token_hash(request.cookies.get(COOKIE, "")), int(time.time()))).fetchone()
        if row is None:
            raise HTTPException(401, "Sign in to open your workspace.")
        return row

    def owner(user=Depends(identity)):
        if user["role"] != "client":
            raise HTTPException(403, "Sign in with a client account for private records.")
        return user

    def reviewer(user=Depends(identity)):
        if user["role"] != "bank":
            raise HTTPException(403, "Sign in with a bank reviewer account.")
        return user

    @router.get("/bank/reviews")
    def reviews(user=Depends(reviewer)):
        with store.connect() as db:
            return [row[0] for row in db.execute("SELECT case_id FROM reviewed_cases WHERE owner=? ORDER BY case_id", (user["id"],))]

    @router.put("/bank/reviews/{case_id}")
    def mark_reviewed(case_id: str, user=Depends(reviewer)):
        if not any(case["id"] == case_id for case in case_gallery()):
            raise HTTPException(404, "Unknown fictional case.")
        with store.connect() as db:
            db.execute("UPDATE worksheets SET status='reviewed' WHERE owner=? AND case_id=?", (user["id"], case_id))
            db.execute("INSERT OR IGNORE INTO reviewed_cases VALUES(?,?)", (user["id"], case_id))
        return {"reviewed": case_id}

    def case_rules(case_id):
        case = next((case for case in example_cases() if case["id"] == case_id), None)
        if case is None:
            raise HTTPException(404, "Unknown fictional case.")
        return {rule["rule_id"] for rule in case["assessment"]["baseline"]["checks"]}

    @router.get("/bank/worksheets")
    def worksheet_statuses(user=Depends(reviewer)):
        with store.connect() as db:
            return dict(db.execute("SELECT case_id,status FROM worksheets WHERE owner=?", (user["id"],)).fetchall())

    @router.get("/bank/worksheets/{case_id}", response_model=Worksheet)
    def read_worksheet(case_id: str, user=Depends(reviewer)):
        case_rules(case_id)
        params = (user["id"], case_id)
        with store.connect() as db:
            row = db.execute("SELECT status,notes FROM worksheets WHERE owner=? AND case_id=?", params).fetchone()
            if row:
                return {"status": row["status"], "notes": json.loads(store.cipher.decrypt(row["notes"]))}
            reviewed = db.execute("SELECT 1 FROM reviewed_cases WHERE owner=? AND case_id=?", params).fetchone()
            return {"status": "reviewed" if reviewed else "in_progress", "notes": {}}

    @router.put("/bank/worksheets/{case_id}", response_model=Worksheet)
    def save_worksheet(case_id: str, data: Worksheet, user=Depends(reviewer)):
        if data.notes.keys() - case_rules(case_id) or any(len(note) > 500 for note in data.notes.values()):
            raise HTTPException(422, "Use the case rule IDs and keep each note within 500 characters.")
        params = (user["id"], case_id)
        with store.connect() as db:
            db.execute("INSERT INTO worksheets VALUES(?,?,?,?) ON CONFLICT(owner,case_id) DO UPDATE SET "
                       "status=excluded.status,notes=excluded.notes",
                       (*params, data.status, store.cipher.encrypt(json.dumps(data.notes).encode())))
            if data.status == "reviewed":
                db.execute("INSERT OR IGNORE INTO reviewed_cases VALUES(?,?)", params)
            else:
                db.execute("DELETE FROM reviewed_cases WHERE owner=? AND case_id=?", params)
        return data

    def session(db, user_id, request, response):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute("DELETE FROM sessions WHERE expires<=? OR token=?",
                   (now, token_hash(request.cookies.get(COOKIE, ""))))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token), user_id, now + SESSION_SECONDS))
        response.set_cookie(COOKIE, token, httponly=True, secure=store.production,
                            samesite="strict", max_age=SESSION_SECONDS, path="/v2")

    @router.post("/auth/register", status_code=201)
    def register(data: Credentials, request: Request, response: Response):
        name = data.username.lower()
        salt = secrets.token_bytes(16)
        digest = password_digest(data.password, salt)
        with store.connect() as db:
            try:
                user_id = db.execute("INSERT INTO users(username,salt,digest,role) VALUES(?,?,?,?)",
                                     (name, salt, digest, data.role)).lastrowid
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Choose another username.") from None
            session(db, user_id, request, response)
        return {"username": name, "role": data.role}

    @router.post("/auth/login")
    def login(data: Credentials, request: Request, response: Response):
        with store.connect() as db:
            row = db.execute("SELECT * FROM users WHERE username=?", (data.username.lower(),)).fetchone()
            digest = password_digest(data.password, row["salt"] if row else bytes(16))
            if not hmac.compare_digest(digest, row["digest"] if row else bytes(32)) or not row or row["role"] != data.role:
                raise HTTPException(401, "Incorrect username or password.")
            session(db, row["id"], request, response)
            return {"username": row["username"], "role": row["role"]}

    @router.get("/auth/me")
    def me(user=Depends(identity)):
        return {"username": user["username"], "role": user["role"]}

    @router.post("/auth/logout")
    def logout(request: Request, response: Response):
        with store.connect() as db:
            db.execute("DELETE FROM sessions WHERE token=?", (token_hash(request.cookies.get(COOKIE, "")),))
        response.delete_cookie(COOKIE, path="/v2", httponly=True, samesite="strict", secure=store.production)
        return {"signed_out": True}

    @router.get("/assessments")
    def assessments(user=Depends(owner)):
        with store.connect() as db:
            rows = db.execute("SELECT id,created,payload FROM assessments WHERE owner=? ORDER BY created DESC,rowid DESC",
                              (user["id"],))
            records = []
            for row in rows:
                snapshot = json.loads(store.cipher.decrypt(row["payload"]))
                if snapshot.get("version") == 3:
                    result = snapshot["assessment"]
                    records.append({"id": row["id"], "created": row["created"], "version": 3,
                                    "revision": snapshot.get("revision", 1), "source": snapshot.get("source"),
                                    "name": snapshot.get("name"), "loan_status": result["loan_status"],
                                    "product": result["product"], "amount": result["baseline"]["principal_inr"],
                                    "term": snapshot["application"]["loan_term_months"]})
                    continue
                application = snapshot["application"]
                records.append({"id": row["id"], "created": row["created"],
                                "name": snapshot.get("name"), "meets_policy": not snapshot["assessment"]["reason_codes"],
                                "amount": application["loan_amount_inr"], "term": application["loan_term_months"]})
            return records

    @router.put("/assessments/{record_id}")
    def save(record_id: UUID, data: Application, user=Depends(owner)):
        return store_snapshot(record_id, {"application": data.model_dump(), "assessment": evaluate(data)}, user)

    @router.put("/product-reports/{record_id}")
    def save_product_report(record_id: UUID, data: SaveProduct, user=Depends(owner)):
        snapshot = {"version": 3, "application": data.application.model_dump(exclude_none=True),
                    "assessment": complete(data), "source": data.source, "previous_id": data.previous_id}
        return store_snapshot(record_id, snapshot, user)

    def store_snapshot(record_id, snapshot, user):
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT payload FROM assessments WHERE owner=? AND id=?",
                                  (user["id"], str(record_id))).fetchone()
            if existing:
                old = json.loads(store.cipher.decrypt(existing[0]))
                if (old["application"] != snapshot["application"] or
                        old.get("previous_id") != snapshot.get("previous_id") or
                        old.get("source", "personal") != snapshot.get("source", "personal") or
                        old["assessment"].get("objective") != snapshot["assessment"].get("objective")):
                    raise HTTPException(409, "This saved assessment already exists.")
            else:
                if parent_id := snapshot.get("previous_id"):
                    row = db.execute("SELECT payload FROM assessments WHERE owner=? AND id=?",
                                     (user["id"], parent_id)).fetchone()
                    if row is None:
                        raise HTTPException(404, "Previous assessment unavailable.")
                    parent = json.loads(store.cipher.decrypt(row[0]))
                    before, after = parent["application"], snapshot["application"]
                    if before.get("product", "personal") != after["product"]:
                        raise HTTPException(422, "A revision must use the original loan product.")
                    if parent.get("source") == "fictional" and snapshot["source"] != "fictional":
                        raise HTTPException(422, "Revisions of a fictional example keep their example label.")
                    snapshot["revision"] = parent.get("revision", 1) + 1
                    snapshot["changes"] = {k: [before.get(k), after.get(k)] for k in sorted(before.keys() | after.keys())
                                           if before.get(k) != after.get(k)}
                    snapshot["previous_status"] = parent["assessment"].get("loan_status") or (
                        "Outside earlier policy" if parent["assessment"].get("reason_codes") else "Met earlier policy")
                    previous_base = parent["assessment"].get("baseline", {})
                    snapshot["previous_metrics"] = {key: previous_base[key] for key in
                        ("monthly_emi_inr", "total_interest_inr") if key in previous_base}
                    snapshot["previous_policy"] = parent["assessment"]["policy_id"]
                    snapshot["name"] = parent.get("name")
                if db.execute("SELECT COUNT(*) FROM assessments WHERE owner=?", (user["id"],)).fetchone()[0] >= 100:
                    raise HTTPException(409, "Your workspace holds 100 assessments. Delete one to save another.")
                db.execute("INSERT INTO assessments VALUES(?,?,?,?)",
                           (user["id"], str(record_id), int(time.time()), store.cipher.encrypt(json.dumps(snapshot).encode())))
        return {"id": str(record_id)}

    @router.put("/assessments/{record_id}/name")
    def rename(record_id: UUID, data: AssessmentName, user=Depends(owner)):
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            params = (user["id"], str(record_id))
            row = db.execute("SELECT payload FROM assessments WHERE owner=? AND id=?", params).fetchone()
            if row is None:
                raise HTTPException(404, "Assessment unavailable.")
            snapshot = json.loads(store.cipher.decrypt(row[0]))
            snapshot["name"] = data.name.strip()
            payload = store.cipher.encrypt(json.dumps(snapshot).encode())
            db.execute("UPDATE assessments SET payload=? WHERE owner=? AND id=?", (payload, *params))
        return {"name": snapshot["name"]}

    @router.get("/assessments/{record_id}")
    def open_assessment(record_id: UUID, user=Depends(owner)):
        with store.connect() as db:
            row = db.execute("SELECT payload FROM assessments WHERE owner=? AND id=?",
                             (user["id"], str(record_id))).fetchone()
        if not row:
            raise HTTPException(404, "Assessment unavailable.")
        return json.loads(store.cipher.decrypt(row[0]))

    @router.delete("/assessments/{record_id}", status_code=204)
    def delete_assessment(record_id: UUID, user=Depends(owner)):
        with store.connect() as db:
            if not db.execute("DELETE FROM assessments WHERE owner=? AND id=?", (user["id"], str(record_id))).rowcount:
                raise HTTPException(404, "Assessment unavailable.")

    @router.get("/documents")
    def documents(user=Depends(owner)):
        with store.connect() as db:
            rows = db.execute("SELECT id,created,name,bytes FROM documents WHERE owner=? ORDER BY created DESC,rowid DESC",
                              (user["id"],))
            return [{"id": row["id"], "created": row["created"], "bytes": row["bytes"],
                     "filename": store.cipher.decrypt(row["name"]).decode()} for row in rows]

    @router.post("/documents", status_code=201)
    def upload(data: Document, user=Depends(owner)):
        if not re.fullmatch(r"[\w .()-]+\.pdf", data.filename, re.IGNORECASE) or data.filename.startswith("."):
            raise HTTPException(422, "Use a PDF filename containing letters, numbers, spaces or dashes.")
        try:
            raw = base64.b64decode(data.content_base64, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(422, "Invalid file encoding.") from None
        if len(raw) > MAX_DOCUMENT:
            raise HTTPException(413, "PDF files must be at most 2 MiB.")
        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
            raise HTTPException(422, "Choose a PDF file.")
        identifier = str(uuid4())
        with store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT COUNT(*) FROM documents WHERE owner=?", (user["id"],)).fetchone()[0]
            if count >= 10:
                raise HTTPException(409, "Your workspace holds ten PDFs. Delete one before uploading another.")
            db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",
                       (user["id"], identifier, int(time.time()), store.cipher.encrypt(data.filename.encode()),
                        store.cipher.encrypt(raw), len(raw)))
        return {"id": identifier}

    @router.get("/documents/{record_id}")
    def download(record_id: UUID, user=Depends(owner)):
        with store.connect() as db:
            row = db.execute("SELECT payload FROM documents WHERE owner=? AND id=?",
                             (user["id"], str(record_id))).fetchone()
        if not row:
            raise HTTPException(404, "Document unavailable.")
        return Response(store.cipher.decrypt(row[0]), media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="document.pdf"'})

    @router.delete("/documents/{record_id}", status_code=204)
    def delete_document(record_id: UUID, user=Depends(owner)):
        with store.connect() as db:
            if not db.execute("DELETE FROM documents WHERE owner=? AND id=?", (user["id"], str(record_id))).rowcount:
                raise HTTPException(404, "Document unavailable.")

    return router
