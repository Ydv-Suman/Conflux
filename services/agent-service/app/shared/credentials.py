"""AES-256-GCM credential encryption using keys from AGENT_CREDENTIAL_KEYS env var.

Key format in env: JSON object mapping key-id → base64-encoded 32-byte key.
Active key set by AGENT_CREDENTIAL_ACTIVE_KEY env var.

Encrypted payload stored as: "key-id:base64(nonce + ciphertext + tag)"
"""
import base64
import json
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _load_keys() -> dict[str, bytes]:
    raw = os.environ.get("AGENT_CREDENTIAL_KEYS", "{}")
    parsed = json.loads(raw.strip("'\""))
    return {kid: base64.b64decode(k) for kid, k in parsed.items()}


def _active_key_id() -> str:
    kid = os.environ.get("AGENT_CREDENTIAL_ACTIVE_KEY", "")
    if not kid:
        raise RuntimeError("AGENT_CREDENTIAL_ACTIVE_KEY not set")
    return kid


def encrypt(plaintext: str) -> str:
    keys = _load_keys()
    kid = _active_key_id()
    key = keys.get(kid)
    if not key:
        raise RuntimeError(f"Credential key '{kid}' not found in AGENT_CREDENTIAL_KEYS")
    nonce = os.urandom(12)
    aesgcm = AESGCM(key)
    ct = aesgcm.encrypt(nonce, plaintext.encode(), None)
    payload = base64.b64encode(nonce + ct).decode()
    return f"{kid}:{payload}"


def decrypt(token: str) -> str:
    if ":" not in token:
        raise ValueError("Invalid credential token format")
    kid, payload = token.split(":", 1)
    keys = _load_keys()
    key = keys.get(kid)
    if not key:
        raise RuntimeError(f"Credential key '{kid}' not found — cannot decrypt")
    raw = base64.b64decode(payload)
    nonce, ct = raw[:12], raw[12:]
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ct, None).decode()
