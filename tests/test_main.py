import os

from main import load_env_file


def test_env_file_loaded_without_overriding_real_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comment\nTELEGRAM_BOT_TOKEN="abc:123"\nTELEGRAM_CHAT_ID=42\n\nBROKEN LINE\n', encoding="utf-8")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "from-env")
    load_env_file(env)
    assert os.environ["TELEGRAM_BOT_TOKEN"] == "abc:123"
    assert os.environ["TELEGRAM_CHAT_ID"] == "from-env"


def test_missing_env_file_is_ignored(tmp_path):
    load_env_file(tmp_path / "missing.env")
