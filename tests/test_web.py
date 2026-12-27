import pytest
from django.test import Client


@pytest.mark.django_db
def test_health_and_safety_headers(client):
    response = client.get("/api/health")
    assert response.json() == {"status": "ok"}
    assert "default-src 'self'" in response["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
    assert response["Cache-Control"] == "private, no-store"
    assert response["X-Content-Type-Options"] == "nosniff"


def test_every_file_has_the_safety_headers(settings, tmp_path):
    (tmp_path / "index.html").write_text("<title>Moneylamp</title>")
    settings.WHITENOISE_ROOT = tmp_path
    response = Client().get("/index.html")
    assert b"Moneylamp" in b"".join(response.streaming_content)
    assert "frame-ancestors 'none'" in response["Content-Security-Policy"]
    assert response["X-Frame-Options"] == "DENY"


@pytest.mark.django_db
def test_app_pages_load_the_app_and_files_do_not(client, settings, tmp_path):
    (tmp_path / "index.html").write_text("<title>Moneylamp</title>")
    settings.WEB_DIR = tmp_path
    assert b"Moneylamp" in b"".join(client.get("/activity").streaming_content)
    assert client.get("/activity/12").status_code == 200
    assert client.get("/missing.js").status_code == 404
    assert client.get("/admin/").status_code == 200  # only the app, there is no admin site
