# Licence key format

This file defines the SwimSQL licence key, format 1. Two programs must follow it exactly: the key exchange function on swimsql.com, which issues keys, and the licence check in the app (`licensing.py`). Both build or read the same bytes, so any change starts here.

## Overview

A licence key states three facts about one purchase (the major version, the order reference and the buyer's email address) and carries an Ed25519 signature over them. The app checks the signature with the public key built into it, offline. Only the private key can create a valid signature, and it never enters this repository.

Ed25519 signatures are deterministic: the same payload signed with the same private key always gives the same signature. The payload therefore contains nothing that changes between two exchanges of the same purchase (no issue date, nothing random), so the same purchase always gives the same key.

## Payload

The payload is four lines of text, in this order, joined by a single line feed (`\n`, byte `0x0A`), with no line feed after the last line, encoded as UTF-8:

| Line | Content | Example |
|---|---|---|
| 1 | Format line: always `SWIMSQL-LICENCE-1` for this format | `SWIMSQL-LICENCE-1` |
| 2 | Major version, in decimal digits without leading zeros | `2` |
| 3 | Order reference: Paddle's transaction ID, exactly as Paddle returns it; for keys issued without a sale, `valterra-own-use` (Valterra's own key) or `valterra-test-<date>` (test keys) | `txn_01hv8wptq8987qeep44cyrewp9`, `valterra-test-20261213` |
| 4 | Email address, exactly as Paddle records it for the transaction | `anna.example@example.com` |

Rules:

- No field may be empty, and no field may contain a line feed (`\n`) or a carriage return (`\r`).
- Fields are copied unchanged: no change of case, no trimming, no Unicode normalisation (some letters, such as `é`, can be stored as bytes in more than one way). The same fields then always give the same bytes, and so the same key.
- A later format gets a new format line (`SWIMSQL-LICENCE-2`) and its own section in this file; format 1 stays as defined here. Every later format keeps the key text (prefix, base64url payload, `.`, signature), the Ed25519 signature with the same key pair, and the format line as line 1, so that an older SwimSQL can still tell that a key was made for a newer one.

## Key text

```
SWIMSQL-<payload>.<signature>
```

- `SWIMSQL-`: a fixed prefix, so a key is recognisable.
- `<payload>`: the payload bytes in base64url without padding.
- `<signature>`: the 64-byte Ed25519 signature over the payload bytes, in base64url without padding.
- `.` separates the two parts; neither part can contain it.

Base64url is the URL-safe alphabet of RFC 4648, section 5: `A–Z`, `a–z`, `0–9`, `-` and `_`. The `=` signs that ordinary base64 adds at the end (padding, to make the length a multiple of 4) are left off; a program that decodes the key adds them back first, because most decoders require them. A key is about 200 characters long.

## Issuing a key (key exchange function)

Keys for buyers are issued by the key exchange function. Keys issued without a sale (Valterra's own key, test keys) are made with `tools/make_licence_key.py` in this repository, which reads the private key from standard input and follows the same rules.

1. Confirm the purchase with Paddle.
2. Take the transaction ID and the email address from Paddle's record of the transaction, never from what the buyer typed.
3. Refuse to issue a key if either value is empty or contains a line feed or carriage return.
4. Build the payload, sign it with the private key, and join prefix, payload and signature as above.

## Checking a key (app, `licensing.py`)

1. Remove all whitespace (spaces, tabs, line breaks), which copying or saving may add.
2. **Form:** the text starts with `SWIMSQL-`, the rest contains exactly one `.`, and both parts decode as base64url. Otherwise: not a SwimSQL licence key.
3. **Signature:** the signature is valid for the payload bytes under the built-in public key. Otherwise: not a valid key. Nothing in the payload is read before this check succeeds.
4. **Format line:** the payload decodes as UTF-8 (otherwise: not a valid key) and its first line is `SWIMSQL-LICENCE-1`. A validly signed key with another first line was made for a newer version of SwimSQL. This check comes before the next one, because a later format may have a different number of lines.
5. **Payload:** exactly four non-empty lines. Otherwise: not a valid key.
6. **Major version:** equal to the app's own major version. Otherwise: the key belongs to another major version.

A key that passes all six checks is valid; the app shows the email address from line 4.

## Example

Payload (four lines):

```
SWIMSQL-LICENCE-1
2
txn_01hv8wptq8987qeep44cyrewp9
anna.example@example.com
```

Key, signed with a throwaway private key for this example only (the app refuses it):

```
SWIMSQL-U1dJTVNRTC1MSUNFTkNFLTEKMgp0eG5fMDFodjh3cHRxODk4N3FlZXA0NGN5cmV3cDkKYW5uYS5leGFtcGxlQGV4YW1wbGUuY29t.HmJsQipTNVWym6SjbZyVeleis02k8cI3xj2KR9TfjsxJrsg_brx1V-CrGS2xxozX9LJAqpH30aJIZuT0ZZhuAg
```
