from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.errors import AppError, app_error_handler, insufficient_points


def _make_app() -> FastAPI:
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)

    @app.get("/boom")
    def boom():
        raise insufficient_points("Warriors only has 300 points left.")

    return app


def test_app_error_renders_standard_envelope():
    client = TestClient(_make_app())
    response = client.get("/boom")
    assert response.status_code == 400
    assert response.json() == {
        "error": {"code": "INSUFFICIENT_POINTS", "message": "Warriors only has 300 points left."}
    }
