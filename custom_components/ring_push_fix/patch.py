"""Runtime fix for firebase-messaging 0.4.5, used by Ring for push events.

Ring sends Web Push headers whose keys come without base64 padding and may
carry extra parameters (``dh=...;p256ecdsa=...``, ``salt=...;rs=4096``).
firebase-messaging 0.4.5 raises ``binascii.Error: Incorrect padding`` on such
a message and shuts the whole push client down, so Ring "ding" events never
reach Home Assistant. The same fix lives in github.com/mistermakc/firebase.

This module has no Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

import logging
import re
from base64 import urlsafe_b64decode
from importlib.metadata import PackageNotFoundError, version

_LOGGER = logging.getLogger(__name__)

# Versions whose code this patch was checked against.
SUPPORTED_VERSIONS = {"0.4.5"}
_MARKER = "_ring_push_fix_applied"


def _b64decode_padded(value: str) -> bytes:
    data = value.strip().encode("ascii")
    return urlsafe_b64decode(data + b"=" * (-len(data) % 4))


def _param(value: str, name: str) -> str:
    """Return parameter ``name`` from a header value.

    The library already cut the first characters off (``dh=`` / ``salt=``),
    so the value is either the bare parameter, possibly followed by more
    parameters, or a header in another order that still contains ``name=``.
    """
    match = re.search(rf"(?:^|[;,\s]){name}=([^;,\s]+)", value)
    if match:
        return match.group(1)
    return re.split(r"[;,\s]", value.strip(), maxsplit=1)[0]


def installed_version() -> str | None:
    try:
        return version("firebase-messaging")
    except PackageNotFoundError:
        return None


def apply() -> bool:
    """Patch FcmPushClient. Returns True if the patch is active."""
    from firebase_messaging import fcmpushclient  # noqa: PLC0415

    client = fcmpushclient.FcmPushClient
    if getattr(client, _MARKER, False):
        return True

    found = installed_version()
    if found not in SUPPORTED_VERSIONS:
        _LOGGER.warning(
            "firebase-messaging %s is not a version this fix was checked "
            "against (%s); not patching. Check whether the upstream fix "
            "makes this integration unnecessary.",
            found,
            ", ".join(sorted(SUPPORTED_VERSIONS)),
        )
        return False

    original_decrypt = client._decrypt_raw_data
    original_handle = client._handle_data_message

    def _decrypt_raw_data(credentials, crypto_key_str, salt_str, raw_data):
        crypto_key = _b64decode_padded(_param(crypto_key_str, "dh"))
        salt = _b64decode_padded(_param(salt_str, "salt"))
        # Hand over standard padded base64 so the original code decodes it.
        return original_decrypt(
            credentials,
            _encode(crypto_key),
            _encode(salt),
            raw_data,
        )

    def _handle_data_message(self, msg):
        try:
            return original_handle(self, msg)
        except Exception:  # noqa: BLE001
            # The caller still acknowledges the message afterwards, so it is
            # not delivered again and the client keeps listening.
            _LOGGER.exception(
                "Ring push message %s could not be handled, skipping it",
                getattr(msg, "persistent_id", "?"),
            )
            try:
                self._try_increment_error_count(fcmpushclient.ErrorType.NOTIFY)
            except Exception:  # noqa: BLE001
                pass
            return None

    client._decrypt_raw_data = staticmethod(_decrypt_raw_data)
    client._handle_data_message = _handle_data_message
    setattr(client, _MARKER, True)
    _LOGGER.info("Patched firebase-messaging %s for Ring push events", found)
    return True


def _encode(data: bytes) -> str:
    from base64 import urlsafe_b64encode  # noqa: PLC0415

    return urlsafe_b64encode(data).decode("ascii")
