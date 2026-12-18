from __future__ import annotations

import pytest

from bondmon.config import CLI_RISK_WARNING, CredentialError, Credentials, load_credentials


def test_env_takes_precedence_over_dotenv(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INNO_APP_KEY=dot_k\nINNO_APP_SECRET=dot_s\n", encoding="utf-8")
    monkeypatch.setenv("INNO_APP_KEY", "env_k")
    monkeypatch.setenv("INNO_APP_SECRET", "env_s")

    creds = load_credentials(dotenv_path=env_file)
    assert creds == Credentials(app_key="env_k", app_secret="env_s", origin="env")


def test_dotenv_used_without_mutating_os_environ(monkeypatch, tmp_path):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("INNO_APP_KEY=dot_k\nINNO_APP_SECRET=dot_s\n", encoding="utf-8")

    creds = load_credentials(dotenv_path=env_file)
    assert creds.origin == "dotenv"
    assert creds.app_key == "dot_k"
    import os
    assert "INNO_APP_KEY" not in os.environ


def test_cli_fallback_prints_risk_warning_without_leaking_key(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    creds = load_credentials(cli_key="secret_k_123", cli_secret="secret_s_456", dotenv_path=tmp_path / ".env")
    captured = capsys.readouterr()
    assert creds.origin == "cli"
    assert CLI_RISK_WARNING in captured.err
    assert "secret_k_123" not in captured.err
    assert "secret_s_456" not in captured.err


def test_missing_credentials_raises_with_guidance(monkeypatch, tmp_path):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    with pytest.raises(CredentialError) as exc:
        load_credentials(dotenv_path=tmp_path / ".env")
    msg = str(exc.value)
    assert "INNO_APP_KEY" in msg and ".env" in msg and "--app-key" in msg


def test_credentials_repr_masks_secrets():
    creds = Credentials(app_key="abcd1234", app_secret="wxyz9876", origin="env")
    r = repr(creds)
    assert "abcd1234" not in r and "wxyz9876" not in r
