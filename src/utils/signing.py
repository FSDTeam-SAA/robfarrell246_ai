"""HMAC-SHA256 callback signing helpers; transport and retries do not belong here."""

import hashlib
import hmac

SIGNATURE_HEADER = "X-Signature"
TIMESTAMP_HEADER = "X-Signature-Timestamp"


def sign_payload(secret: str, timestamp: int, body: bytes) -> str:
    """Return `sha256=<hex>` over `"{timestamp}.{body}"`."""
    message = str(timestamp).encode() + b"." + body
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(secret: str, timestamp: int, body: bytes, signature: str) -> bool:
    """Constant-time check of a signature produced by `sign_payload`."""
    return hmac.compare_digest(sign_payload(secret, timestamp, body), signature)
