"""Generate the key pair for web push notifications. Run once: python -m app.tools.vapid"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


key = ec.generate_private_key(ec.SECP256R1())
private = key.private_numbers().private_value.to_bytes(32, "big")
public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
print("Add these to your environment (keep the private key secret):\n")
print(f"PLANX_VAPID_PUBLIC_KEY={b64(public)}")
print(f"PLANX_VAPID_PRIVATE_KEY={b64(private)}")
