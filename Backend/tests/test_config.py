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
