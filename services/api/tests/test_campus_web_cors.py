"""Browser preflights must authorize the actual client headers, not all origins."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
origin = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8080").split(",")[0].strip()


@pytest.mark.parametrize(("path", "headers"), [
    ("/v1/campus/me/institutions", "authorization,cache-control,pragma"),
    ("/v1/campus-services/alumni/my-institutions", "authorization,cache-control,pragma"),
    ("/v1/library/catalog", "authorization,if-none-match"),
])
def test_browser_preflight_for_private_campus_and_catalog(path, headers):
    response = client.options(path, headers={
        "Origin": origin,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": headers,
    })
    assert response.status_code == 200, response.text
    assert response.headers["access-control-allow-origin"] == origin
    permitted = {v.strip().lower() for v in response.headers["access-control-allow-headers"].split(",")}
    assert set(headers.split(",")) <= permitted


def test_preflight_does_not_open_arbitrary_origins_or_headers():
    for requested_origin, header in ((origin, "x-unapproved"), ("https://untrusted.invalid", "authorization")):
        response = client.options("/v1/campus/me/institutions", headers={
            "Origin": requested_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": header,
        })
        assert response.status_code == 400
    assert client.get("/v1/campus/me/institutions", headers={"Origin": origin}).status_code == 401
