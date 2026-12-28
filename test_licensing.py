# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import hashlib
import io

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_public_key,
)

import db
import licensing
from tools import make_licence_key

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
    monkeypatch.setattr(licensing, "PUBLIC_KEY_PEM", public_pem)
    return key


def make_key(private_key, payload):
    """Sign payload bytes and return the key text."""
    signature = private_key.sign(payload)
    return (
        licensing.KEY_PREFIX
        + licensing.encode_base64url(payload)
        + "."
        + licensing.encode_base64url(signature)
    )


def refused_with(text):
    """Check text, which must be refused, and return the message."""
    with pytest.raises(licensing.InvalidKeyError) as error:
        licensing.check_key(text)
    return str(error.value)


# --- Payload tests ---

def test_build_payload_matches_format_document():
    """
    Guards against the payload drifting from docs/licence-key-format.md:
    same bytes and same base64url as the document's example.
    """
    payload = licensing.build_payload(2, ORDER, EMAIL)
    assert payload == (
        b"SWIMSQL-LICENCE-1\n2\ntxn_01hv8wptq8987qeep44cyrewp9\n"
        b"anna.example@example.com"
    )
    assert licensing.encode_base64url(payload) == (
        "U1dJTVNRTC1MSUNFTkNFLTEKMgp0eG5fMDFodjh3cHRxODk4N3FlZXA0NGN5cmV3cDkK"
        "YW5uYS5leGFtcGxlQGV4YW1wbGUuY29t"
    )


@pytest.mark.parametrize(
    "order, email",
    [("", EMAIL), (ORDER, ""), ("txn\n1", EMAIL), (ORDER, "a@b.c\r")],
)
def test_build_payload_refuses_empty_or_multiline_fields(order, email):
    with pytest.raises(ValueError):
        licensing.build_payload(2, order, email)


# --- Check tests ---

def test_valid_key_returns_email(private_key):
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    assert licensing.check_key(key) == EMAIL


def test_valid_key_with_spaces_and_line_breaks(private_key):
    """Guards against refusing a key that was wrapped or indented when pasted."""
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    wrapped = "  " + key[:50] + "\n" + key[50:120] + " \r\n\t" + key[120:] + "\n"
    assert licensing.check_key(wrapped) == EMAIL


def test_tampered_payload_refused(private_key):
    """Guards against accepting a key whose email address was changed."""
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    signature = key.split(".")[1]
    other_payload = licensing.build_payload(2, ORDER, "someone@example.com")
    tampered = (
        licensing.KEY_PREFIX
        + licensing.encode_base64url(other_payload)
        + "."
        + signature
    )
    assert refused_with(tampered) == licensing.NOT_VALID


def test_tampered_signature_refused(private_key):
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    last = "A" if key[-2] != "A" else "B"
    tampered = key[:-2] + last + key[-1]
    assert refused_with(tampered) == licensing.NOT_VALID


def test_key_from_another_private_key_refused(private_key):
    """Guards against accepting a key that Valterra did not sign."""
    other = Ed25519PrivateKey.generate()
    key = make_key(other, licensing.build_payload(2, ORDER, EMAIL))
    assert refused_with(key) == licensing.NOT_VALID


def test_other_major_version_refused(private_key):
    key = make_key(private_key, licensing.build_payload(3, ORDER, EMAIL))
    assert refused_with(key) == "This licence key is for SwimSQL 3, not SwimSQL 2."


def test_unknown_format_refused_as_newer(private_key):
    """
    Guards against calling a newer key invalid: a validly signed key with
    another format line (here with five lines) comes from a newer SwimSQL.
    """
    payload = b"SWIMSQL-LICENCE-2\n2\n" + ORDER.encode() + b"\n" + EMAIL.encode()
    payload += b"\nx"
    assert refused_with(make_key(private_key, payload)) == licensing.NEWER_FORMAT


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
    assert refused_with(make_key(private_key, payload)) == licensing.NOT_VALID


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
    assert refused_with(text) == licensing.NOT_A_KEY


def test_built_in_public_key_fingerprint():
    """Guards against an accidental edit of the public key built into the app."""
    public_key = load_pem_public_key(licensing.PUBLIC_KEY_PEM)
    der = public_key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    assert hashlib.sha256(der).hexdigest() == (
        "d081fc4aaa14b0ce99f8cd75208aac3115123ceba9a05b7d662dc9e0e74de1ff"
    )


# --- Status tests ---

def test_status_line_licensed():
    assert licensing.status_line(EMAIL) == "Licensed to anna.example@example.com"


@pytest.mark.parametrize("count", [0, 12, 19])
def test_status_line_trial_below_limit(monkeypatch, count):
    monkeypatch.setattr(db, "count_performances", lambda: count)
    assert licensing.status_line(None) == (
        f"Trial version: {count} of 20 performances used. "
        "Buy a licence at https://swimsql.com/buy."
    )


@pytest.mark.parametrize("count", [20, 173])
def test_status_line_trial_limit_reached(monkeypatch, count):
    """Guards against "20 of 20 used" or "173 of 20 used" once adding is blocked."""
    monkeypatch.setattr(db, "count_performances", lambda: count)
    assert licensing.status_line(None) == (
        "Trial version: the limit of 20 performances is reached. "
        "Buy a licence at https://swimsql.com/buy to add more."
    )


# --- Key file tests ---

@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    """A temporary data folder: db.DB_PATH points into it for one test."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    return tmp_path


def test_key_file_next_to_database(data_folder):
    assert licensing.key_file_path() == data_folder / "licence-key.txt"


def test_save_valid_key(private_key, data_folder):
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    assert licensing.save_key(key) == EMAIL
    assert licensing.key_file_path().read_text(encoding="utf-8") == key + "\n"


def test_save_wrapped_key_as_one_line(private_key, data_folder):
    """Guards against saving the spaces and line breaks of a pasted key."""
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    licensing.save_key(" " + key[:60] + "\n" + key[60:] + " ")
    assert licensing.key_file_path().read_text(encoding="utf-8") == key + "\n"


def test_save_creates_missing_data_folder(private_key, tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "new" / "swimsql.db")
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    licensing.save_key(key)
    assert (tmp_path / "new" / "licence-key.txt").exists()


def test_save_invalid_key_writes_nothing(data_folder):
    """Guards against saving a refused key."""
    with pytest.raises(licensing.InvalidKeyError):
        licensing.save_key("SWIMSQL-abcd.abcd")
    assert not licensing.key_file_path().exists()


def test_save_invalid_key_keeps_saved_key(private_key, data_folder):
    """Guards against a wrong key replacing a valid key saved before."""
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    licensing.save_key(key)
    with pytest.raises(licensing.InvalidKeyError):
        licensing.save_key("not a key")
    assert licensing.load_saved_key() == EMAIL


def test_load_without_key_file(data_folder):
    assert licensing.load_saved_key() is None


def test_load_saved_key(private_key, data_folder):
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    licensing.save_key(key)
    assert licensing.load_saved_key() == EMAIL


def test_load_edited_key_file(private_key, data_folder):
    """Guards against trusting a key file that was edited after saving."""
    key = make_key(private_key, licensing.build_payload(2, ORDER, EMAIL))
    licensing.save_key(key)
    other = licensing.build_payload(2, ORDER, "someone@example.com")
    edited = (
        licensing.KEY_PREFIX
        + licensing.encode_base64url(other)
        + "."
        + key.split(".")[1]
    )
    licensing.key_file_path().write_text(edited + "\n", encoding="utf-8")
    assert licensing.load_saved_key() is None


def test_load_key_file_that_is_not_text(data_folder):
    """Guards against a crash at startup when the key file holds random bytes."""
    licensing.key_file_path().write_bytes(b"\xff\xfe\x00\x81")
    assert licensing.load_saved_key() is None


def test_load_unreadable_key_file(data_folder):
    """Guards against a crash at startup when the key file cannot be read."""
    licensing.key_file_path().mkdir()
    assert licensing.load_saved_key() is None


# --- Generator script tests ---

def private_pem(private_key):
    """The private key as PEM bytes, as the script reads it from standard input."""
    return private_key.private_bytes(
        Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()
    )


def test_generator_key_accepted_by_app(private_key):
    key = make_licence_key.make_key(
        private_pem(private_key), 2, "valterra-test-20261213", EMAIL
    )
    assert licensing.check_key(key) == EMAIL


def test_generator_same_fields_same_key(private_key):
    """Guards against anything random or time-dependent in the key."""
    pem = private_pem(private_key)
    first = make_licence_key.make_key(pem, 2, "valterra-own-use", EMAIL)
    second = make_licence_key.make_key(pem, 2, "valterra-own-use", EMAIL)
    assert first == second


def test_generator_main_prints_key(private_key, monkeypatch, capsys):
    pem = private_pem(private_key)
    monkeypatch.setattr(
        "sys.argv",
        ["make_licence_key", "--order", "valterra-own-use", "--email", EMAIL],
    )
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(pem)))
    make_licence_key.main()
    key = capsys.readouterr().out.strip()
    assert licensing.check_key(key) == EMAIL


def test_generator_main_refuses_other_private_key(private_key, monkeypatch):
    """Guards against making keys that the app would refuse."""
    other = private_pem(Ed25519PrivateKey.generate())
    monkeypatch.setattr(
        "sys.argv",
        ["make_licence_key", "--order", "valterra-own-use", "--email", EMAIL],
    )
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(other)))
    with pytest.raises(SystemExit):
        make_licence_key.main()
