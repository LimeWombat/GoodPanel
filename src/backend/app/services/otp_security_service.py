# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/otp_security_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import secrets
import time
import uuid
from typing import Any, Dict
from app.core.i18n import tr
logger = logging.getLogger(__name__)
class OtpSecurityService:
    _challenges: Dict[str, Dict[str, Any]] = {}
    DEFAULT_TTL_SECONDS: int = 60
    MAX_CHALLENGES: int = 1000
    @classmethod
    def _cleanup_expired(cls):
        now = time.monotonic()
        expired_keys = [k for k, v in cls._challenges.items() if v['expires_at'] < now]
        for k in expired_keys:
            cls._challenges.pop(k, None)
    @classmethod
    def create_challenge(cls, order_id: int, action_type: str='nova_repurchase') -> Dict[str, Any]:
        cls._cleanup_expired()
        while len(cls._challenges) >= cls.MAX_CHALLENGES:
            cls._challenges.pop(next(iter(cls._challenges)), None)
        challenge_id = str(uuid.uuid4())
        code = f'{secrets.randbelow(9000) + 1000}'
        expires_at = time.monotonic() + cls.DEFAULT_TTL_SECONDS
        warning_message = tr('ВНИМАНИЕ: Вы собираетесь выполнить финансовое действие \'{action_type}\' по заказу #{order_id}. Это приведет к РЕАЛЬНОМУ списанию средств с вашего баланса. Для подтверждения введите защитный код \'{code}\' и отметьте чекбокс согласия.', action_type=action_type, order_id=order_id, code=code)
        cls._challenges[challenge_id] = {'order_id': order_id, 'action_type': action_type, 'code': code, 'expires_at': expires_at}
        logger.info(f'[OtpSecurity] Challenge created for order #{order_id} ({action_type}), id={challenge_id[:8]}...')
        return {'challenge_id': challenge_id, 'code': code, 'expires_in_seconds': cls.DEFAULT_TTL_SECONDS, 'order_id': order_id, 'action_type': action_type, 'warning_message': warning_message}
    @classmethod
    def verify_and_consume(cls, challenge_id: str, input_code: str, confirmed_checkbox: bool, expected_order_id: int) -> tuple[bool, str]:
        cls._cleanup_expired()
        challenge = cls._challenges.pop(challenge_id, None)
        if not challenge:
            return (False, tr('Срок действия защитного кода истек или он уже был использован. Запросите новый код.'))
        else:
            if not confirmed_checkbox:
                return (False, tr('Вы должны явно подтвердить согласие на списание средств (установить чекбокс).'))
            else:
                if str(challenge.get('order_id')) != str(expected_order_id):
                    return (False, tr('Защитный код не соответствует указанному заказу.'))
                else:
                    if not secrets.compare_digest(input_code.strip(), str(challenge.get('code') or '')):
                        return (False, tr('Неверный защитный код.'))
                    else:
                        logger.info(f'[OtpSecurity] Challenge successfully verified and consumed for order #{expected_order_id}')
                        return (True, tr('Успешная верификация безопасности.'))