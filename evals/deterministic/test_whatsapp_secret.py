"""An empty WhatsApp app secret must never produce a webhook handler.

HMAC with an empty key is computable by anyone, so a handler built without
the secret would accept forged payloads.
"""

import pytest

from tini.gateway.whatsapp import _build_handler


def test_build_handler_rejects_empty_app_secret():
    with pytest.raises(ValueError):
        _build_handler("token", "phone-id", "verify", "", "")
