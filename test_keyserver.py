# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Tests for keyserver/: the key exchange must make exactly the keys that the app
accepts. The app and the key exchange each have their own copy of the code that
makes a key; these tests fail as soon as the two copies differ.
"""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

import licensing
from keyserver.src import licence_key
from tools import make_licence_key

ORDER = "txn_01hv8wptq8987qeep44cyrewp9"
EMAILS = [
    "anna.example@example.com",
    "Anna.Example+Swim@Example.COM",  # capital letters and + stay as they are
    "andré@exämple.com",  # letters outside ASCII
]


@pytest.fixture
def private_key_pem(monkeypatch):
    """
    A throwaway private key for one test, as PEM bytes. The app's public key is
    replaced by its other half, so the app accepts the keys it signs.
    """
    key = Ed25519PrivateKey.generate()
    public_pem = key.public_key().public_bytes(
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
    )
    monkeypatch.setattr(licensing, "PUBLIC_KEY_PEM", public_pem)
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())


@pytest.mark.parametrize("email", EMAILS)
def test_both_copies_make_the_same_key(private_key_pem, email):
    fields = (licensing.MAJOR_VERSION, ORDER, email)
    from_keyserver = licence_key.make_key(private_key_pem, *fields)
    from_tool = make_licence_key.make_key(private_key_pem, *fields)
    assert from_keyserver == from_tool


@pytest.mark.parametrize("email", EMAILS)
def test_app_accepts_a_key_from_the_keyserver(private_key_pem, email):
    key = licence_key.make_key(private_key_pem, licensing.MAJOR_VERSION, ORDER, email)
    assert licensing.check_key(key) == email


@pytest.mark.parametrize(
    "order, email",
    [("", EMAILS[0]), (ORDER, ""), ("txn\n1", EMAILS[0]), (ORDER, "a@b.c\r")],
)
def test_empty_field_or_line_break_is_refused(private_key_pem, order, email):
    with pytest.raises(ValueError):
        licence_key.make_key(private_key_pem, licensing.MAJOR_VERSION, order, email)
