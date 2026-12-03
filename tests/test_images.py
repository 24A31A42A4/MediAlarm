"""Tests for local-first medicine image ID registration, listing, and deletion."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app


def test_register_list_delete_local_images_and_legacy_removed(
    tmp_path: Path, monkeypatch
) -> None:
    db_path = tmp_path / "local_img.db"
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(db_path))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")

    with TestClient(app) as client:
        assert client.get("/images").status_code == 401

        tok = client.post("/auth/token", json={"phone_number": "9133755914"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        reg = client.post(
            "/images/register",
            headers=headers,
            json={
                "items": [
                    {"source": "camera", "mime_type": "image/jpeg"},
                    {"source": "gallery", "mime_type": "image/jpeg"},
                ]
            },
        )
        assert reg.status_code == 201
        reg_json = reg.json()
        assert reg_json["scan_id"]
        assert len(reg_json["images"]) == 2
        assert reg_json["images"][0]["file_path"] == "local"
        assert reg_json["images"][0]["source"] == "camera"
        assert reg_json["images"][1]["source"] == "gallery"

        list_resp = client.get("/images", headers=headers)
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 2

        img_id = reg_json["images"][0]["id"]
        other_tok = client.post("/auth/token", json={"phone_number": "9999999999"}).json()[
            "access_token"
        ]
        other_headers = {"Authorization": f"Bearer {other_tok}"}

        assert client.delete(f"/images/{img_id}").status_code == 401
        assert client.delete(f"/images/{img_id}", headers=other_headers).status_code == 404
        assert client.delete(f"/images/{img_id}", headers=headers).status_code == 204
        assert len(client.get("/images", headers=headers).json()) == 1

        # Legacy backend-disk endpoints are completely removed
        route_paths = {getattr(r, "path", None) for r in app.routes}
        assert "/images/upload" not in route_paths
        assert "/images/{image_id}/file" not in route_paths
        assert "/images/extract" not in route_paths
        assert client.post("/images/upload", headers=headers).status_code in (404, 405)
        assert client.get(f"/images/{img_id}/file", headers=headers).status_code in (404, 405)
        assert client.post("/images/extract", headers=headers, json={"image_ids": [img_id]}).status_code in (404, 405)
