# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/s3_store.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import datetime as dt
import hashlib
import hmac
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlsplit
import httpx
from app.core.i18n import tr, tr_key
from app.core.net_safety import PRIVATE_NET_MSG, InternalTransport, PinnedClient, UnsafeAddressError, env_proxy_applies, looks_internal, resolve_not_metadata, resolve_public_host, validate_internal_url, validate_public_https_url
TIMEOUT = httpx.Timeout(30.0, read=300.0, write=300.0)
EMPTY_SHA = hashlib.sha256(b'').hexdigest()
class S3Error(Exception):
    pass
@dataclass
class S3Object:
    key: str
    size: int
    modified: str
def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()
def _file_sha256(path: Path) -> str:
    # ***<module>._file_sha256: Failure: Compilation Error
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda /: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()
_PLAIN_ERRORS = {'AccessDenied': tr_key('нет доступа — проверьте ключи и права ключа на бакет'), 'InvalidAccessKeyId': tr_key('неверный ключ доступа (Access Key ID)'), 'SignatureDoesNotMatch': tr_key('неверный ключ доступа или секретный ключ'), 'NoSuchBucket': tr_key('бакета с таким именем нет'), 'AuthorizationHeaderMalformed': tr_key('неверный регион'), 'QuotaExceeded': tr_key('закончилось место в хранилище')}
_HINT = tr_key('Если хранилище в вашей внутренней сети, включите «Хранилище во внутренней сети» в настройках копии.')
class S3Store:
    pass
    def __init__(self, endpoint: str, region: str, bucket: str, key_id: str, secret: str, prefix: str='', internal: bool=False):
        endpoint = (endpoint or '').strip().rstrip('/')
        if endpoint and '://' not in endpoint:
                endpoint = 'https://' + endpoint
        if not endpoint or not bucket or (not key_id) or (not secret):
            raise S3Error(tr('Заполните адрес хранилища, бакет и оба ключа'))
        else:
            self.internal = bool(internal)
            self._internal_http = None
            try:
                if self.internal:
                    self._hostname, self._port = validate_internal_url(endpoint, err_cls=S3Error)
                else:
                    self._hostname, self._port = validate_public_https_url(endpoint, err_cls=S3Error)
            except S3Error as e:
                if not self.internal and looks_internal(endpoint):
                    raise S3Error(f'{e}. {tr(_HINT)}') from e
                else:
                    raise
            self.endpoint = endpoint
            self.host = urlsplit(endpoint).netloc
            self.region = (region or 'us-east-1').strip()
            self.bucket = bucket.strip()
            self.key_id = key_id.strip()
            self.secret = secret.strip()
            self.prefix = prefix.strip().strip('/')
    def key(self, name: str) -> str:
        if self.prefix:
            return f'{self.prefix}/{name}'
        else:
            return name
    def _signed(self, method: str, key: str, query: Optional[Dict[str, str]]=None, payload_hash: str=EMPTY_SHA) -> Tuple[str, Dict[str, str]]:
        now = dt.datetime.now(dt.timezone.utc)
        amz_date, day = (now.strftime('%Y%m%dT%H%M%SZ'), now.strftime('%Y%m%d'))
        path = '/' + quote(self.bucket, safe='') + ('/' + quote(key, safe='/~') if key else '')
        canonical_query = '&'.join((f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}" for k, v in sorted((query or {}).items())))
        headers = {'host': self.host, 'x-amz-content-sha256': payload_hash, 'x-amz-date': amz_date}
        signed_headers = ';'.join(sorted(headers))
        canonical = '\n'.join([method, path, canonical_query, ''.join((f'{k}:{headers[k]}\n' for k in sorted(headers))), signed_headers, payload_hash])
        scope = f'{day}/{self.region}/s3/aws4_request'
        to_sign = '\n'.join(['AWS4-HMAC-SHA256', amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        k = _hmac(_hmac(_hmac(_hmac(('AWS4' + self.secret).encode(), day), self.region), 's3'), 'aws4_request')
        signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
        headers['Authorization'] = f'AWS4-HMAC-SHA256 Credential={self.key_id}/{scope}, SignedHeaders={signed_headers}, Signature={signature}'
        url = self.endpoint + path + (f'?{canonical_query}' if canonical_query else '')
        return (url, headers)
    @staticmethod
    def _raise(res: httpx.Response, what: str) -> None:
        code = ''
        try:
            code = ET.fromstring(res.text).findtext('Code') or ''
        except ET.ParseError:
            pass
        plain = tr(_PLAIN_ERRORS[code]) if code in _PLAIN_ERRORS else f'{code}' if code else f'HTTP {res.status_code}'
        raise S3Error(tr('Хранилище: {what} — {plain}', what=what, plain=plain))
    def _client(self) -> httpx.Client:
        if self.internal:
            if env_proxy_applies(self.endpoint):
                self._internal_http = httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=True)
                return self._internal_http
            else:
                self._internal_http = httpx.Client(transport=InternalTransport(), timeout=TIMEOUT, follow_redirects=False, trust_env=True)
                return self._internal_http
        else:
            return PinnedClient(timeout=TIMEOUT, follow_redirects=False)
    def _check_host(self) -> None:
        if self.internal:
            if env_proxy_applies(self.endpoint):
                resolve_not_metadata(self._hostname, self._port, err_cls=S3Error)
            return None
        else:
            try:
                resolve_public_host(self._hostname, self._port, err_cls=S3Error)
            except S3Error as e:
                if looks_internal(self.endpoint) or str(e) == tr(PRIVATE_NET_MSG):
                    raise S3Error(f'{e}. {tr(_HINT)}') from e
                else:
                    raise
    @staticmethod
    def _unreachable(e: httpx.HTTPError) -> S3Error:
        msg = tr('Хранилище недоступно: {type_name}', type_name=type(e).__name__)
        if isinstance(e.__cause__, UnsafeAddressError):
            msg = f'{msg}. {tr(_HINT)}'
        return S3Error(msg)
    def _request(self, method: str, key: str, query: Optional[Dict[str, str]]=None, **kw: Any) -> httpx.Response:
        # irreducible cflow, using cdg fallback
        # ***<module>.S3Store._request: Failure: Compilation Error
        self._check_host()
        payload_hash = kw.pop('payload_hash', EMPTY_SHA)
        url, headers = self._signed(method, key, query, payload_hash)
        headers.update(kw.pop('headers', {}))
        with self._client() as client:
            return client.request(method, url, headers=headers, **kw)
                    except httpx.HTTPError as e:
                            raise self._unreachable(e) from e
    def put_file(self, path: Path, name: str) -> None:
        size = path.stat().st_size
        with open(path, 'rb') as f:
            res = self._request('PUT', self.key(name), payload_hash=_file_sha256(path), headers={'Content-Length': str(size), 'Content-Type': 'application/octet-stream'}, content=f)
        if res.status_code not in [200, 201]:
            self._raise(res, tr('не сохранила файл'))
    def put_bytes(self, data: bytes, name: str) -> None:
        res = self._request('PUT', self.key(name), payload_hash=hashlib.sha256(data).hexdigest(), content=data)
        if res.status_code not in [200, 201]:
            self._raise(res, tr('не сохранила файл'))
    def get_bytes(self, name: str) -> bytes:
        res = self._request('GET', self.key(name))
        if res.status_code != 200:
            self._raise(res, tr('не отдала файл'))
        return res.content
    def download(self, name: str, dst: Path) -> None:
        self._check_host()
        url, headers = self._signed('GET', self.key(name))
        part = dst.with_name(dst.name + '.part')
        try:
            with self._client() as client:
                with client.stream('GET', url, headers=headers) as res:
                    if res.status_code != 200:
                        res.read()
                        self._raise(res, tr('не отдала файл'))
                    with open(part, 'wb') as f:
                        for block in res.iter_bytes(1048576):
                            f.write(block)
            part.replace(dst)
        except httpx.HTTPError as e:
            raise self._unreachable(e) from e
        finally:
            part.unlink(missing_ok=True)
    def delete(self, name: str) -> None:
        res = self._request('DELETE', self.key(name))
        if res.status_code not in [200, 204]:
            self._raise(res, tr('не удалила файл'))
    def list(self) -> List[S3Object]:
        out = []
        token = None
        base = self.key('')
        while True:
            query = {'list-type': '2', 'prefix': base, 'max-keys': '1000'}
            if token:
                query['continuation-token'] = token
            res = self._request('GET', '', query)
            if res.status_code != 200:
                self._raise(res, tr('не показала список файлов'))
            root = ET.fromstring(res.text)
            ns = root.tag.split('}')[0] + '}' if root.tag.startswith('{') else ''
            for item in root.findall(f'{ns}Contents'):
                key = item.findtext(f'{ns}Key') or ''
                name = key[len(base):]
                if name and '/' not in name:
                        out.append(S3Object(name, int(item.findtext(f'{ns}Size') or 0), item.findtext(f'{ns}LastModified') or ''))
            if (root.findtext(f'{ns}IsTruncated') or '').lower() != 'true':
                return out
            else:
                token = root.findtext(f'{ns}NextContinuationToken')
                if not token:
                    return out