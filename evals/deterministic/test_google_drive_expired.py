"""DETERMINISTIC EVAL — an expired Google Drive login says how to fix it, not the raw OAuth error."""

import json

import pytest

pytest.importorskip("google.oauth2.credentials")

from google.auth.exceptions import RefreshError  # noqa: E402

from tini.memory.knowledge import google_drive  # noqa: E402


def _token(home):
    (home / "google-drive-token.json").write_text(json.dumps({
        "type": "authorized_user", "client_id": "c", "client_secret": "s", "refresh_token": "r",
        "token": "t", "expiry": "2020-01-01T00:00:00Z", "scopes": google_drive.DRIVE_OAUTH_SCOPES,
    }), encoding="utf-8")


def test_invalid_grant_becomes_a_reconnect_instruction(tmp_path, monkeypatch):
    _token(tmp_path)

    def refuse(self, request):
        raise RefreshError("invalid_grant: Bad Request", {"error": "invalid_grant"})

    monkeypatch.setattr("google.oauth2.credentials.Credentials.refresh", refuse)
    with pytest.raises(RuntimeError) as err:
        google_drive._credentials(tmp_path)
    message = str(err.value)
    assert "tini connect google-drive" in message and "invalid_grant" not in message
    assert isinstance(err.value.__cause__, RefreshError), "the original error stays attached for debugging"


def test_a_missing_token_still_reports_not_connected(tmp_path):
    assert google_drive._credentials(tmp_path) is None
