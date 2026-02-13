from __future__ import annotations

from pathlib import Path

from liza_codex_app_new.app import create_app


def test_index_loads(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data")
    app.config.update(TESTING=True)

    with app.test_client() as client:
        response = client.get("/")

    assert response.status_code == 200
    assert b"Punch List Recorder" in response.data


def test_core_api_endpoints(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data")
    app.config.update(TESTING=True)

    with app.test_client() as client:
        problems = client.get("/api/problems")
        equipment = client.get("/api/equipment")
        records = client.get("/api/records")

    assert problems.status_code == 200
    assert isinstance(problems.json.get("problems", []), list)
    assert equipment.status_code == 200
    assert isinstance(equipment.json.get("equipment", []), list)
    assert records.status_code == 200
    assert isinstance(records.json.get("records", []), list)
