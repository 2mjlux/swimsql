# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import hashlib

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_pem_public_key,
)

import licence

ORDER = "txn_01hv8wptq8987qeep44cyrewp9"
EMAIL = "anna.example@example.com"


# --- Fixtures and helpers ---

@pytest.fixture
def private_key(monkeypatch):
    """
    A throwaway key pair for one test: the app's public key is replaced by its
    public half, so keys signed with the private half are valid.
    """
    key = Ed25519PrivateKey.generate()
    public_pem = key.public_key().public_bytes(
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
    )
    monkeypatch.setattr(licence, "PUBLIC_KEY_PEM", public_pem)
    return key


def make_key(private_key, payload):
    """Sign payload bytes and return the key text."""
    signature = private_key.sign(payload)
    return (
        licence.KEY_PREFIX
        + licence.encode_base64url(payload)
        + "."
        + licence.encode_base64url(signature)
    )


def refused_with(text):
    """Check text, which must be refused, and return the message."""
    with pytest.raises(licence.InvalidKeyError) as error:
        licence.check_key(text)
    return str(error.value)


# --- Payload tests ---

def test_build_payload_matches_format_document():
    """
    Guards against the payload drifting from docs/licence-key-format.md:
    same bytes and same base64url as the document's example.
    """
    payload = licence.build_payload(2, ORDER, EMAIL)
    assert payload == (
        b"SWIMSQL-LICENCE-1\n2\ntxn_01hv8wptq8987qeep44cyrewp9\n"
        b"anna.example@example.com"
    )
    assert licence.encode_base64url(payload) == (
        "U1dJTVNRTC1MSUNFTkNFLTEKMgp0eG5fMDFodjh3cHRxODk4N3FlZXA0NGN5cmV3cDkK"
        "YW5uYS5leGFtcGxlQGV4YW1wbGUuY29t"
    )


@pytest.mark.parametrize(
    "order, email",
    [("", EMAIL), (ORDER, ""), ("txn\n1", EMAIL), (ORDER, "a@b.c\r")],
)
def test_build_payload_refuses_empty_or_multiline_fields(order, email):
    with pytest.raises(ValueError):
        licence.build_payload(2, order, email)


# --- Check tests ---

def test_valid_key_returns_email(private_key):
    key = make_key(private_key, licence.build_payload(2, ORDER, EMAIL))
    assert licence.check_key(key) == EMAIL


def test_valid_key_with_spaces_and_line_breaks(private_key):
    """Guards against refusing a key that was wrapped or indented when pasted."""
    key = make_key(private_key, licence.build_payload(2, ORDER, EMAIL))
    wrapped = "  " + key[:50] + "\n" + key[50:120] + " \r\n\t" + key[120:] + "\n"
    assert licence.check_key(wrapped) == EMAIL


def test_tampered_payload_refused(private_key):
    """Guards against accepting a key whose email address was changed."""
    key = make_key(private_key, licence.build_payload(2, ORDER, EMAIL))
    signature = key.split(".")[1]
    other_payload = licence.build_payload(2, ORDER, "someone@example.com")
    tampered = (
        licence.KEY_PREFIX + licence.encode_base64url(other_payload) + "." + signature
    )
    assert refused_with(tampered) == licence.NOT_VALID


def test_tampered_signature_refused(private_key):
    key = make_key(private_key, licence.build_payload(2, ORDER, EMAIL))
    last = "A" if key[-2] != "A" else "B"
    tampered = key[:-2] + last + key[-1]
    assert refused_with(tampered) == licence.NOT_VALID


def test_key_from_another_private_key_refused(private_key):
    """Guards against accepting a key that Valterra did not sign."""
    other = Ed25519PrivateKey.generate()
    key = make_key(other, licence.build_payload(2, ORDER, EMAIL))
    assert refused_with(key) == licence.NOT_VALID


def test_other_major_version_refused(private_key):
    key = make_key(private_key, licence.build_payload(3, ORDER, EMAIL))
    assert refused_with(key) == "This licence key is for SwimSQL 3, not SwimSQL 2."


def test_unknown_format_refused_as_newer(private_key):
    """
    Guards against calling a newer key invalid: a validly signed key with
    another format line (here with five lines) comes from a newer SwimSQL.
    """
    payload = b"SWIMSQL-LICENCE-2\n2\n" + ORDER.encode() + b"\n" + EMAIL.encode()
    payload += b"\nx"
    assert refused_with(make_key(private_key, payload)) == licence.NEWER_FORMAT


@pytest.mark.parametrize(
    "payload",
    [
        b"SWIMSQL-LICENCE-1\n2\n" + ORDER.encode(),
        b"SWIMSQL-LICENCE-1\n2\n" + ORDER.encode() + b"\n" + EMAIL.encode() + b"\nx",
        b"SWIMSQL-LICENCE-1\n2\n\n" + EMAIL.encode(),
        b"SWIMSQL-LICENCE-1\n2\n" + ORDER.encode() + b"\n\xff",
    ],
)
def test_signed_payload_with_wrong_content_refused(private_key, payload):
    """Three lines, five lines, an empty line, and bytes that are not UTF-8."""
    assert refused_with(make_key(private_key, payload)) == licence.NOT_VALID


@pytest.mark.parametrize(
    "text",
    [
        "",
        "hello",
        "SWIMSQL",
        "SWIMSQL-abcd",
        "SWIMSQL-ab.cd.ef",
        "SWIMSQL-.abcd",
        "SWIMSQL-abcd.",
        "SWIMSQL-ab+c.abcd",
        "SWIMSQL-ab/c.abcd",
        "SWIMSQL-a.abcd",
        "swimsql-abcd.abcd",
    ],
)
def test_malformed_key_refused(private_key, text):
    """Guards against crashing on, or accepting, text that is not a key."""
    assert refused_with(text) == licence.NOT_A_KEY


def test_built_in_public_key_fingerprint():
    """Guards against an accidental edit of the public key built into the app."""
    public_key = load_pem_public_key(licence.PUBLIC_KEY_PEM)
    der = public_key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    assert hashlib.sha256(der).hexdigest() == (
        "d081fc4aaa14b0ce99f8cd75208aac3115123ceba9a05b7d662dc9e0e74de1ff"
    )
