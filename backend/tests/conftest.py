import os
import shutil
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="trustchain-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["UPLOAD_DIR"] = f"{_TMP}/uploads"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-0123456789"
os.environ["MAX_UPLOAD_MB"] = "1"
os.environ["GEMINI_API_KEY"] = ""  # tests must never use a real key from .env
os.environ["GEMINI_MAX_RETRIES"] = "2"
os.environ["GEMINI_RETRY_BASE_SECONDS"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

INVOICE = """TAX INVOICE
Vendor Name: Acme Industrial Supplies Pvt Ltd
Vendor ID: VND-1001
Invoice Number: INV-2026-001
Invoice Date: 05-01-2026
Due Date: 04/02/2026
Purchase Order: PO-7788
PO Amount: ₹8,00,000.00
Invoice Amount: ₹8,00,000
GST Amount: ₹1,22,033.90
Bank Account: HDFC 50100123456789
Approval Status: Pending
Approved By: Rahul Sharma
"""


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree(os.environ["UPLOAD_DIR"], ignore_errors=True)
    Path(os.environ["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
    with TestClient(app) as c:
        yield c


def make_user(client, username="admin_user", password="Passw0rd!x"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    tok = client.post("/api/auth/login", json={"username": username, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture()
def admin(client):
    return make_user(client)  # first registered user becomes admin


@pytest.fixture()
def analyst(client, admin):
    return make_user(client, "analyst_one")


def upload(client, headers, name, content, ctype="application/octet-stream"):
    if isinstance(content, str):
        content = content.encode()
    return client.post("/api/documents/upload", headers=headers, files={"file": (name, content, ctype)})


@pytest.fixture(autouse=True)
def _reset_gemini():
    from app.services.gemini_client import set_gemini
    set_gemini(None)
    yield
    set_gemini(None)
