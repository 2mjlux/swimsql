# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Feasibility test for the key exchange function: can a Python Worker sign
licence keys with the same cryptography package as the app?

It signs a fixed test payload with a throwaway key and compares the result with
the key that tools/make_licence_key.py made from the same inputs on a desktop
computer. Ed25519 signatures are always the same for the same key and payload,
so the two keys must match character for character.

The real key exchange will replace this file.
"""

import base64

from workers import Response, WorkerEntrypoint

# A throwaway key, made for this test only and published with it. The app does
# not accept the keys it signs. Never put Valterra's private key in this file.
TEST_PRIVATE_KEY_PEM = b"""-----BEGIN PRIVATE KEY-----
MC4CAQAwBQYDK2VwBCIEIIAdUITmnaPBhrj6WL3bT16PxuweMDs4gb6/p3AOWGQF
-----END PRIVATE KEY-----
"""

# The four payload lines: format line, major version, order reference, email.
TEST_PAYLOAD = b"SWIMSQL-LICENCE-1\n2\nvalterra-test-feasibility\ntest@example.com"

# Made on a desktop computer by make_key() in tools/make_licence_key.py, from
# the key and payload above.
EXPECTED_KEY = (
    "SWIMSQL-U1dJTVNRTC1MSUNFTkNFLTEKMgp2YWx0ZXJyYS10ZXN0LWZlYXNpYmlsaXR5"
    "CnRlc3RAZXhhbXBsZS5jb20.7Icmoh1WiO52YJ3KnvTHl_893Y2IgAfo-_92XC67UafAPIi"
    "NjVrkXUybGNCQOWoBNYfli1WDHfJjHancfINgAQ"
)


def encode_base64url(data):
    """Return data in base64url without padding, as text (as in licensing.py)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        # Imported here, not at the top of the file: Cloudflare allows random
        # numbers only while it handles a visit, and cryptography asks for some
        # when it is first imported.
        from cryptography.hazmat.primitives.serialization import (
            load_pem_private_key,
        )

        private_key = load_pem_private_key(TEST_PRIVATE_KEY_PEM, password=None)
        signature = private_key.sign(TEST_PAYLOAD)
        key = (
            "SWIMSQL-"
            + encode_base64url(TEST_PAYLOAD)
            + "."
            + encode_base64url(signature)
        )
        if key == EXPECTED_KEY:
            return Response("OK: the Worker made the expected key.\n")
        return Response("FAILED: the Worker made a different key:\n" + key + "\n")
