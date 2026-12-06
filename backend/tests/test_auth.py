from tests.conftest import make_user


def test_register_login_me_and_roles(client):
    h1 = make_user(client, "first_user")
    h2 = make_user(client, "second_user")
    assert client.get("/api/auth/me", headers=h1).json()["role"] == "admin"
    assert client.get("/api/auth/me", headers=h2).json()["role"] == "analyst"


def test_password_is_hashed(client):
    from app.core.database import SessionLocal
    from app.models import User
    make_user(client, "hash_check", "Sup3rSecret!")
    with SessionLocal() as db:
        u = db.query(User).filter_by(username="hash_check").one()
        assert u.password_hash != "Sup3rSecret!" and u.password_hash.startswith("$2")


def test_duplicate_username_and_validation(client):
    make_user(client, "dupe_user")
    assert client.post("/api/auth/register", json={"username": "dupe_user", "password": "Passw0rd!x"}).status_code == 409
    assert client.post("/api/auth/register", json={"username": "x", "password": "Passw0rd!x"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "okname", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={"username": "bad name!", "password": "Passw0rd!x"}).status_code == 422


def test_bad_credentials_and_unauthenticated(client):
    make_user(client, "real_user")
    assert client.post("/api/auth/login", json={"username": "real_user", "password": "wrongpass1"}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/documents").status_code == 401
