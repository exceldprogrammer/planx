"""Creates the web push (VAPID) key pair on first start and keeps it in the database, encrypted.

You can still set PLANX_VAPID_PUBLIC_KEY / PLANX_VAPID_PRIVATE_KEY yourself; those win if present.
Never change the keys once people have turned notifications on, or their devices stop receiving them.
"""

import base64
import logging

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from .config import get_settings
from .crypto import decrypt, encrypt
from .db import SessionLocal
from .models import AppKey

log = logging.getLogger("planx.keys")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def new_vapid_pair() -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return _b64(public), _b64(private)


def ensure_vapid_keys() -> None:
    s = get_settings()
    if s.push_enabled or not s.auto_vapid:
        return
    try:
        with SessionLocal() as db:
            pub, priv = db.get(AppKey, "vapid_public"), db.get(AppKey, "vapid_private")
            if not (pub and priv):
                public, private = new_vapid_pair()
                db.add_all([AppKey(name="vapid_public", value=encrypt(public)),
                            AppKey(name="vapid_private", value=encrypt(private))])
                try:
                    db.commit()
                except IntegrityError:  # another server instance made them first
                    db.rollback()
                pub, priv = db.get(AppKey, "vapid_public"), db.get(AppKey, "vapid_private")
            public, private = decrypt(pub.value), decrypt(priv.value)
    except (OperationalError, ProgrammingError):
        log.warning("push keys not ready (database not migrated yet?)")
        return
    if public and private:
        s.vapid_public_key, s.vapid_private_key = public, private
    else:
        log.error("stored push keys can't be decrypted: was PLANX_SECRET_KEY changed?")
