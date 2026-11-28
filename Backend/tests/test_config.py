from app.core.config import Settings


def test_settings_read_supabase_secret_key(monkeypatch) -> None:
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")

    settings = Settings(_env_file=None)

    assert settings.supabase_secret_key == "sb_secret_test"
    assert "supabase_service_role_key" not in Settings.model_fields


def test_admin_headers_send_secret_key_on_apikey_only() -> None:
    from scripts.create_admin import admin_headers

    headers = admin_headers("sb_secret_test")

    assert headers == {
        "apikey": "sb_secret_test",
        "Content-Type": "application/json",
    }


def test_tests_use_the_local_docker_database_and_inert_supabase() -> None:
    from urllib.parse import urlparse

    from app.core.config import get_settings

    settings = get_settings()
    assert urlparse(settings.database_url).hostname == "localhost"
    assert settings.supabase_url == "https://test-project.supabase.co"
    assert settings.bff_shared_secret == "test-bff-secret"
