"""Tests for decoding Web Push headers in data messages."""

import base64
import os

import http_ece
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from firebase_messaging.fcmpushclient import (
    FcmPushClient,
    _b64decode_padded,
    _header_param,
)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


@pytest.mark.parametrize("length", range(1, 40))
def test_b64decode_padded_accepts_unpadded_and_padded(length):
    raw = os.urandom(length)
    unpadded = _b64(raw)
    padded = base64.urlsafe_b64encode(raw).decode("ascii")
    assert _b64decode_padded(unpadded) == raw
    assert _b64decode_padded(padded) == raw


@pytest.mark.parametrize(
    ("header", "name", "expected"),
    [
        ("dh=ABC", "dh", "ABC"),
        ("dh=ABC;p256ecdsa=XYZ", "dh", "ABC"),
        ("p256ecdsa=XYZ;dh=ABC", "dh", "ABC"),
        ("dh=ABC, p256ecdsa=XYZ", "dh", "ABC"),
        ("salt=S1", "salt", "S1"),
        ("salt=S1;rs=4096", "salt", "S1"),
        ("keyid=p256dh;salt=S1", "salt", "S1"),
    ],
)
def test_header_param(header, name, expected):
    assert _header_param(header, name) == expected


def test_header_param_missing_raises():
    with pytest.raises(RuntimeError):
        _header_param("p256ecdsa=XYZ", "dh")


def test_decrypt_with_unpadded_keys_and_extra_params():
    """A real aesgcm push whose keys come without base64 padding."""
    receiver_key = ec.generate_private_key(ec.SECP256R1())
    auth_secret = os.urandom(16)
    credentials = {
        "keys": {
            "private": _b64(
                receiver_key.private_bytes(
                    serialization.Encoding.DER,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            ),
            "secret": _b64(auth_secret),
        }
    }
    receiver_pub = receiver_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )

    sender_key = ec.generate_private_key(ec.SECP256R1())
    sender_pub = sender_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    salt = os.urandom(16)
    payload = b'{"ding": true}'
    raw_data = http_ece.encrypt(
        payload,
        salt=salt,
        private_key=sender_key,
        dh=receiver_pub,
        auth_secret=auth_secret,
        version="aesgcm",
    )

    crypto_key_header = f"dh={_b64(sender_pub)};p256ecdsa={_b64(os.urandom(65))}"
    encryption_header = f"salt={_b64(salt)};rs=4096"

    decrypted = FcmPushClient._decrypt_raw_data(
        credentials,
        _header_param(crypto_key_header, "dh"),
        _header_param(encryption_header, "salt"),
        raw_data,
    )
    assert decrypted == payload
