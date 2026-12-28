# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Make a licence key for a buyer, in the format of docs/licence-key-format.md.

This is a deliberate copy of a few lines of licensing.py and
tools/make_licence_key.py: only the files in this folder are uploaded to
Cloudflare, so the Worker cannot import those two. test_keyserver.py checks
that both make identical keys. A change on one side needs the same change on
the other.
"""

import base64

KEY_PREFIX = "SWIMSQL-"
FORMAT_LINE = "SWIMSQL-LICENCE-1"


def build_payload(major_version, order_reference, email):
    """
    Return the payload bytes: four lines joined by line feeds, as UTF-8.
    Raises ValueError if a field is empty or contains a line break.
    """
    fields = [FORMAT_LINE, str(major_version), order_reference, email]
    for field in fields:
        if not field or "\n" in field or "\r" in field:
            raise ValueError("Licence key fields must be non-empty single lines.")
    return "\n".join(fields).encode("utf-8")


def encode_base64url(data):
    """Return data in base64url without padding, as text."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_key(private_key_pem, major_version, order_reference, email):
    """
    Return the key text for these fields, signed with the private key
    (PEM bytes).
    """
    # Imported here, not at the top of the file: Cloudflare allows random
    # numbers only while it handles a visit, and cryptography asks for some
    # when it is first imported.
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    private_key = load_pem_private_key(private_key_pem, password=None)
    payload = build_payload(major_version, order_reference, email)
    signature = private_key.sign(payload)
    return (
        KEY_PREFIX + encode_base64url(payload) + "." + encode_base64url(signature)
    )
