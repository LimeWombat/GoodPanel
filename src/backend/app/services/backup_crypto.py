# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/backup_crypto.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import base64
import hashlib
import json
import os
import struct
from pathlib import Path
from typing import Any, BinaryIO, Dict, Tuple
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from app.core.i18n import tr
MAGIC = b'PANELBK1'
CHUNK = 1048576
SCRYPT_N, SCRYPT_R, SCRYPT_P = (32768, 8, 1)
MIN_PASSWORD = 8
SUFFIX = '.enc'
class BackupCryptoError(Exception):
    pass
def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()
def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode())
def _password_key(password: str, salt: bytes, n: int=SCRYPT_N, r: int=SCRYPT_R, p: int=SCRYPT_P) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(password.encode('utf-8'))
def new_keys(password: str) -> Tuple[str, Dict[str, Any]]:
    if len(password or '') < MIN_PASSWORD:
        raise BackupCryptoError(tr('Пароль — не короче {MIN_PASSWORD} символов', MIN_PASSWORD=MIN_PASSWORD))
    else:
        private = X25519PrivateKey.generate()
        raw = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        salt, nonce = (os.urandom(16), os.urandom(12))
        sealed = {'kdf': 'scrypt', 'n': SCRYPT_N, 'r': SCRYPT_R, 'p': SCRYPT_P, 'salt': _b64(salt), 'nonce': _b64(nonce), 'ct': _b64(AESGCM(_password_key(password, salt)).encrypt(nonce, raw, public)), 'pub': _b64(public)}
        return (_b64(public), sealed)
def unseal(sealed: Dict[str, Any], password: str) -> X25519PrivateKey:
    try:
        key = _password_key(password, _unb64(sealed['salt']), int(sealed['n']), int(sealed['r']), int(sealed['p']))
        raw = AESGCM(key).decrypt(_unb64(sealed['nonce']), _unb64(sealed['ct']), _unb64(sealed['pub']))
    except InvalidTag:
        raise BackupCryptoError(tr('Неверный пароль бэкапов')) from None
    except (KeyError, ValueError, TypeError):
        raise BackupCryptoError(tr('Файл ключа повреждён')) from None
    return X25519PrivateKey.from_private_bytes(raw)
def check_password(sealed: Dict[str, Any], password: str) -> None:
    unseal(sealed, password)
def fingerprint(public_b64: str) -> str:
    return hashlib.sha256(_unb64(public_b64)).hexdigest()[:12]
def _file_key(shared: bytes, header: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=hashlib.sha256(header).digest(), info=b'panel-backup').derive(shared)
def _nonce(prefix: bytes, n: int) -> bytes:
    return prefix + struct.pack('>I', n)
def encrypt_file(src: Path, dst: Path, public_b64: str, sealed: Dict[str, Any]) -> None:
    # ***<module>.encrypt_file: Failure: Different control flow
    recipient = X25519PublicKey.from_public_bytes(_unb64(public_b64))
    ephemeral = X25519PrivateKey.generate()
    prefix = os.urandom(8)
    header = json.dumps({'v': 1, 'alg': 'X25519-HKDF-SHA256-AES256GCM', 'epk': _b64(ephemeral.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)), 'nonce_prefix': _b64(prefix), 'chunk': CHUNK, 'name': src.name, 'sealed_key': sealed}, separators=(',', ':')).encode()
    aes = AESGCM(_file_key(ephemeral.exchange(recipient), header))
    part = dst.with_name(dst.name + '.part')
    with open(src, 'rb') as fin:
        with open(part, 'wb') as fout:
            fout.write(MAGIC + struct.pack('>I', len(header)) + header)
            n = 0
            block = fin.read(CHUNK)
            while True:
                nxt = fin.read(CHUNK)
                last = not nxt
                ct = aes.encrypt(_nonce(prefix, n), block, b'last' if last else b'more')
                fout.write(struct.pack('>I', len(ct)) + ct)
                if last:
                    pass
                else:
                    block, n = (nxt, n + 1)
    os.replace(part, dst)
def read_header(fin: BinaryIO) -> Tuple[bytes, Dict[str, Any]]:
    if fin.read(len(MAGIC)) != MAGIC:
        raise BackupCryptoError(tr('Это не зашифрованный бэкап панели'))
    else:
        size, = struct.unpack('>I', fin.read(4))
        if not 0 < size < 1000000:
            raise BackupCryptoError(tr('Файл бэкапа повреждён'))
        else:
            header = fin.read(size)
            try:
                return (header, json.loads(header))
            except ValueError:
                raise BackupCryptoError(tr('Файл бэкапа повреждён')) from None
def decrypt_file(src: Path, dst: Path, password: str) -> str:
    # ***<module>.decrypt_file: Failure: Different control flow
    part = dst.with_name(dst.name + '.part')
    try:
        with open(src, 'rb') as fin:
            header, meta = read_header(fin)
            private = unseal(meta['sealed_key'], password)
            epk = X25519PublicKey.from_public_bytes(_unb64(meta['epk']))
            aes = AESGCM(_file_key(private.exchange(epk), header))
            prefix = _unb64(meta['nonce_prefix'])
            with open(part, 'wb') as fout:
                n = 0
                while True:
                    raw_len = fin.read(4)
                    if len(raw_len) < 4:
                        raise BackupCryptoError(tr('Файл бэкапа обрезан — скачайте его заново'))
                    size, = struct.unpack('>I', raw_len)
                    ct = fin.read(size)
                    if len(ct) < size:
                        raise BackupCryptoError(tr('Файл бэкапа обрезан — скачайте его заново'))
                    last = fin.peek(1) == b'' if hasattr(fin, 'peek') else False
                    try:
                        fout.write(aes.decrypt(_nonce(prefix, n), ct, b'last' if last else b'more'))
                    except InvalidTag:
                        raise BackupCryptoError(tr('Файл бэкапа повреждён или обрезан')) from None
                    if last:
                        pass
                    else:
                        n += 1
        os.replace(part, dst)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return str(meta.get('name') or dst.name)