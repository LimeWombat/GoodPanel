# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plugin_uncertain.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
from typing import Optional
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.order import Order
def mark_uncertain(order: Order, reason: str) -> None:
    if not order.supplier_payload_encrypted:
        order.supplier_payload_encrypted = encrypt_secret(json.dumps({'state': 'uncertain', 'error': reason}))
def uncertain_reason(order: Order) -> Optional[str]:
    if not order.supplier_payload_encrypted:
        return
    else:
        try:
            data = json.loads(decrypt_secret(order.supplier_payload_encrypted) or '{}')
        except ValueError:
            return None
        if not isinstance(data, dict) or data.get('state') != 'uncertain':
            return None
        else:
            return str(data.get('error') or '')