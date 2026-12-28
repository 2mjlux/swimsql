# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Make a SwimSQL licence key, signed with Valterra's private key, for keys issued
without a sale: Valterra's own key and test keys. Keys for buyers come from the
key exchange function. Format: docs/licence-key-format.md.

The private key is read from standard input, so it never has to be saved to a
file. Run it from the repository folder, as a module (-m), so that it finds
licensing.py:

    <command that prints the private key> | python -m tools.make_licence_key \\
        --order valterra-own-use --email you@example.com

--order is line 3 of the key: valterra-own-use for Valterra's own key,
valterra-test-<date> (e.g. valterra-test-20261213) for a test key.
"""

import argparse
import sys

from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
    load_pem_private_key,
    load_pem_public_key,
)

import licensing


def make_key(private_key_pem, major_version, order_reference, email):
    """
    Return the key text for these fields, signed with the private key
    (PEM bytes).
    """
    private_key = load_pem_private_key(private_key_pem, password=None)
    payload = licensing.build_payload(major_version, order_reference, email)
    signature = private_key.sign(payload)
    return (
        licensing.KEY_PREFIX
        + licensing.encode_base64url(payload)
        + "."
        + licensing.encode_base64url(signature)
    )


def belongs_to_app(private_key_pem):
    """
    Return True if the private key (PEM bytes) belongs to the public key built
    into the app, so that the app will accept the keys it signs.
    """
    raw = (Encoding.Raw, PublicFormat.Raw)
    own_public = load_pem_private_key(private_key_pem, password=None).public_key()
    app_public = load_pem_public_key(licensing.PUBLIC_KEY_PEM)
    return own_public.public_bytes(*raw) == app_public.public_bytes(*raw)


def main():
    parser = argparse.ArgumentParser(
        prog="python -m tools.make_licence_key",
        description="Make a SwimSQL licence key. "
        "The private key is read from standard input."
    )
    parser.add_argument(
        "--order", required=True, help="valterra-own-use or valterra-test-<date>"
    )
    parser.add_argument("--email", required=True, help="email address in the key")
    parser.add_argument(
        "--major",
        type=int,
        default=licensing.MAJOR_VERSION,
        help=f"major version (default {licensing.MAJOR_VERSION})",
    )
    args = parser.parse_args()
    private_key_pem = sys.stdin.buffer.read()
    if not belongs_to_app(private_key_pem):
        sys.exit("This private key does not belong to the public key in the app.")
    print(make_key(private_key_pem, args.major, args.order, args.email))


if __name__ == "__main__":
    main()
