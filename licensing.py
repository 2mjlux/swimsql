# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Licence keys: checking a key against the format in
docs/licence-key-format.md.

Like db.py, this module never prints and never asks the user anything: it
returns results or raises InvalidKeyError, whose message is meant for the user.
"""

import base64
import binascii
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import load_pem_public_key

import db

MAJOR_VERSION = 2
KEY_PREFIX = "SWIMSQL-"
FORMAT_LINE = "SWIMSQL-LICENCE-1"
KEY_FILE_NAME = "licence-key.txt"

# Checks signatures; only Valterra's private key can make them. A bytes string
# (b"..."), because load_pem_public_key() reads bytes, not text.
PUBLIC_KEY_PEM = b"""-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEA5YGTXd61FaOPeFmPNIsRjDGtartdRt4+gb0E5NZTFvQ=
-----END PUBLIC KEY-----
"""

BUY_PAGE = "https://swimsql.com/buy"
KEY_PAGE = "https://swimsql.com/key"

NOT_A_KEY = (
    "This is not a SwimSQL licence key. If you bought a licence, copy the whole "
    f"key from {KEY_PAGE}; otherwise, buy one at {BUY_PAGE}."
)
NOT_VALID = (
    "This licence key contains an error. Make sure you copied all of it: "
    f"copy it again from {KEY_PAGE}."
)
NEWER_FORMAT = "This licence key was made for a newer version of SwimSQL."

_BASE64URL = re.compile(r"[A-Za-z0-9_-]+")


class InvalidKeyError(Exception):
    """The licence key was refused; the message says why, for the user."""


# Payload
def build_payload(major_version, order_reference, email):
    """
    Return the payload bytes: four lines (format line, major version, order
    reference, email address) joined by line feeds, encoded as UTF-8.
    Raises ValueError if a field is empty or contains a line break.
    """
    fields = [FORMAT_LINE, str(major_version), order_reference, email]
    for field in fields:
        if not field or "\n" in field or "\r" in field:
            raise ValueError("Licence key fields must be non-empty single lines.")
    return "\n".join(fields).encode("utf-8")


def encode_base64url(data):
    """
    Return data in base64url without padding, as text: the encoding used for
    both parts of a licence key.
    """
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode_base64url(text):
    """
    Return the bytes encoded in text, one part of a licence key (base64url,
    padding optional).
    Raises InvalidKeyError if text is not base64url.
    """
    if not _BASE64URL.fullmatch(text):
        raise InvalidKeyError(NOT_A_KEY)
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except binascii.Error:
        raise InvalidKeyError(NOT_A_KEY)


# Check
def check_key(text):
    """
    Check a licence key and return the email address it was issued to.
    Raises InvalidKeyError, with a message for the user, if the key is refused.
    """
    # 1. Remove all whitespace, which copying or saving may add.
    key = "".join(text.split())

    # 2. Form: prefix, exactly one dot, both parts base64url.
    if not key.startswith(KEY_PREFIX):
        raise InvalidKeyError(NOT_A_KEY)
    parts = key[len(KEY_PREFIX):].split(".")
    if len(parts) != 2:
        raise InvalidKeyError(NOT_A_KEY)
    payload = _decode_base64url(parts[0])
    signature = _decode_base64url(parts[1])

    # 3. Signature: nothing in the payload is read before this succeeds.
    try:
        load_pem_public_key(PUBLIC_KEY_PEM).verify(signature, payload)
    except InvalidSignature:
        raise InvalidKeyError(NOT_VALID)

    # 4. Format line: a validly signed key in another format comes from a
    #    newer SwimSQL (later formats keep line 1 as the format line).
    try:
        lines = payload.decode("utf-8").split("\n")
    except UnicodeDecodeError:
        raise InvalidKeyError(NOT_VALID)
    if lines[0] != FORMAT_LINE:
        raise InvalidKeyError(NEWER_FORMAT)

    # 5. Payload: exactly four non-empty lines.
    if len(lines) != 4 or not all(lines):
        raise InvalidKeyError(NOT_VALID)

    # 6. Major version.
    if lines[1] != str(MAJOR_VERSION):
        raise InvalidKeyError(
            f"This licence key is for SwimSQL {lines[1]}, "
            f"not SwimSQL {MAJOR_VERSION}."
        )
    return lines[3]


# Status
def status_line(email):
    """
    Return the line that says whether SwimSQL is licensed or in trial mode.
    email is the address from a valid saved key, or None in trial mode.
    """
    if email is not None:
        return f"Licensed to {email}"
    count = db.count_performances()
    if count < db.TRIAL_LIMIT:
        return (
            f"Trial version: {count} of {db.TRIAL_LIMIT} performances used. "
            f"Buy a licence at {BUY_PAGE}."
        )
    return (
        f"Trial version: the limit of {db.TRIAL_LIMIT} performances is reached. "
        f"Buy a licence at {BUY_PAGE} to add more."
    )


# Key file
def key_file_path():
    """
    Return the path of the key file: in the data folder, next to the database
    but outside it.
    """
    return db.DB_PATH.parent / KEY_FILE_NAME


def save_key(text):
    """
    Check a licence key and, if it is valid, save it to the key file as one
    line, replacing any key saved before. Return the email address it was
    issued to. Raises InvalidKeyError, and saves nothing, if the key is refused.
    """
    email = check_key(text)
    path = key_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(text.split()) + "\n", encoding="utf-8")
    return email


def load_saved_key():
    """
    Read the key file and check the key again. Return the email address if the
    saved key is valid; return None if there is no key file, if it cannot be
    read, or if the key in it is refused (for example after the file was edited).
    """
    path = key_file_path()
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        return check_key(text)
    except InvalidKeyError:
        return None
