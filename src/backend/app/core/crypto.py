# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/crypto.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import base64
import hashlib
import logging
from functools import lru_cache
from cryptography.fernet import Fernet
from app.core.config import settings
logger = logging.getLogger(__name__)
@lru_cache(maxsize=8)
def _fernet_for_key(raw_key: str) -> Fernet:
    # irreducible cflow, using cdg fallback
    # ***<module>._fernet_for_key: Failure: Compilation Error
    key_bytes = raw_key.encode()
    if len(key_bytes) == 44 and base64.urlsafe_b64decode(key_bytes):
        return Fernet(key_bytes)
                    derived = base64.urlsafe_b64encode(hashlib.sha256(key_bytes).digest())
                    return Fernet(derived)
            except Exception:
                    pass
                    pass
def _get_fernet_instance() -> Fernet:
    return _fernet_for_key(settings.ENCRYPTION_KEY)
def encrypt_secret(plain_text: str | None) -> str | None:
    if not plain_text:
        return
    else:
        fernet = _get_fernet_instance()
        encrypted_bytes = fernet.encrypt(plain_text.encode('utf-8'))
        return encrypted_bytes.decode('utf-8')
def decrypt_secret(cipher_text: str | None) -> str | None:
    if not cipher_text:
        return
    else:
        fernet = _get_fernet_instance()
        try:
            decrypted_bytes = fernet.decrypt(cipher_text.encode('utf-8'))
            return decrypted_bytes.decode('utf-8')
        except Exception as e:
            if cipher_text.startswith('gAAAAA'):
                logger.error(f'Fernet decryption failed for encrypted token: {e}')
                return
            else:
                if settings.ENVIRONMENT == 'production':
                    logger.error('Plaintext secret fallback rejected in production environment.')
                    return
                else:
                    logger.warning('Decryption failed; returning value as plaintext fallback. Ensure credentials are encrypted.')
                    return cipher_text
encrypt_data = encrypt_secret
decrypt_data = decrypt_secret