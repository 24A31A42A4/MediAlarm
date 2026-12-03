"""Tests for 24h JWT auth and registration completion gating."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi.testclient import TestClient

from backend.main import app


def test_jwt_24h_unregistered_then_registered_flow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_HOURS", "24")

    with TestClient(app) as client:
        # 1. Unregistered phone gets 24h JWT and is_registered=False
        tok_resp = client.post("/auth/token", json={"phone_number": "9876543210"})
        assert tok_resp.status_code == 200
        tok_data = tok_resp.json()
        assert tok_data["token_type"] == "bearer"
        assert tok_data["expires_in_hours"] == 24
        assert tok_data["phone_number"] == "9876543210"
        assert tok_data["is_registered"] is False
        assert tok_data["user"] is None

        decoded = jwt.decode(
            tok_data["access_token"],
            "test-secret-key-at-least-32-bytes-long",
            algorithms=["HS256"],
        )
        assert decoded["sub"] == "9876543210"
        assert decoded["exp"] - decoded["iat"] == 24 * 3600

        headers = {"Authorization": f"Bearer {tok_data['access_token']}"}
        me_before = client.get("/auth/me", headers=headers)
        assert me_before.status_code == 200
        assert me_before.json()["is_registered"] is False

        # 2. Mismatched token phone cannot register another phone
        mismatch = client.post(
            "/registration",
            headers=headers,
            json={
                "phone_number": "9999999999",
                "language_preference": "te",
                "full_name": "Other User",
                "age": 40,
                "gender": "male",
            },
        )
        assert mismatch.status_code == 403

        # 3. Complete registration with matching Bearer JWT
        reg_resp = client.post(
            "/registration",
            headers=headers,
            json={
                "phone_number": "9876543210",
                "language_preference": "te",
                "full_name": "Rama Rao",
                "age": 62,
                "gender": "male",
            },
        )
        assert reg_resp.status_code == 201

        # 4. Subsequent /auth/token and /auth/me report is_registered=True
        me_after = client.get("/auth/me", headers=headers)
        assert me_after.status_code == 200
        assert me_after.json()["is_registered"] is True
        assert me_after.json()["user"]["full_name"] == "Rama Rao"

        tok_after = client.post("/auth/token", json={"phone_number": "9876543210"})
        assert tok_after.status_code == 200
        assert tok_after.json()["is_registered"] is True
        assert tok_after.json()["user"]["language_preference"] == "te"


def test_expired_and_invalid_jwt_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "auth.db"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_HOURS", "24")

    expired = jwt.encode(
        {
            "sub": "9876543210",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        "test-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )

    with TestClient(app) as client:
        assert client.get("/auth/me").status_code == 401
        assert (
            client.get("/auth/me", headers={"Authorization": "Bearer bad.token.here"}).status_code
            == 401
        )
        assert (
            client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code
            == 401
        )
