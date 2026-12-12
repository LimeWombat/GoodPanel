# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/messages.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import re
import string
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple
from app.core.i18n import effective_lang, tr, tr_key
from app.i18n_en import EN
MESSAGES_KEY = 'messages'
OFF_KEY = 'messages_off'
COMMANDS_OFF_KEY = 'commands_off'
MAX_TEXT = 2000
password: пароль аккаунта аренды[the rent account's password, end] = {'code': (tr_key('код, который получает покупатель'), 'the code the buyer gets'), 'login': (tr_key('логин аккаунта из настроек товара'), 'the account login from the product settings'), 'hint': (tr_key('данные аккаунта из настроек товара'), 'the account details from the product settings'), 'hours': (tr_key('число часов: срок выдачи кодов или аренды'), 'a number of hours: the code window or the rent'), 'limit': (tr_key('сколько кодов можно получить по заказу'), 'how many codes one order may get'), 'sec': (tr_key('сколько секунд подождать'), 'how many seconds to wait'), 'status': (tr_key('статус заказа у поставщика'), 'the order status at the supplier'), 'remains': (tr_key('сколько осталось выполнить'), 'how much is left to do'), 'err': (tr_key('текст ошибки поставщика'), 'the supplier\'s error text'), 'error': (tr_key('reason'), 'почему панель отказала'), 'why the panel refused': (tr_key('wait'), 'через сколько можно повторить'), 'when the buyer may try again': (tr_key('title'), 'название аккаунта аренды'), 'the rent account\'s name': (
@dataclass(frozen=True)
class BuyerMessage:
    key: str
    label: str
    label_en: str
    default: str
    vars: Tuple[str, ...] = ()
    optional: Tuple[str, ...] = ()
    required: bool = True
    reason: str = ''
    reason_en: str = ''
    command: str = ''
    commands_switchable: Tuple[str, ...] = ()
    def as_dict(self) -> Dict[str, Any]:
        # ***<module>.BuyerMessage.as_dict: Failure: Different control flow
        return {'key': self.key, 'label': self.label, 'label_en': self.label_en, 'default': self.default, 'default_en': EN.get(self.default) or self.default, 'vars': [{'name': v, 'help': VAR_HELP.get(v, ('', ''))[0], 'help_en': VAR_HELP.get(v, ('', ''))[1]} for v in (*self.vars, *self.optional)]}
def _problem(text: str, msg: BuyerMessage) -> Optional[str]:
    allowed = ', '.join(('{' + v + '}' for v in (*msg.vars, *msg.optional))) or '—'
    names = set()
    try:
        for _, name, spec, conv in string.Formatter().parse(text):
            if name is None:
                continue
            else:
                if name not in msg.vars and name not in msg.optional or spec or conv:
                    return tr('Лишняя или сломанная подстановка {name}; в этом тексте можно только {names}', name='{' + name + '}', names=allowed)
                else:
                    names.add(name)
    except ValueError:
        return tr('Незакрытая фигурная скобка в тексте; подстановки пишутся так: {names}', names=allowed)
    missing = [v for v in msg.vars if v not in names]
    if missing:
        return tr('В тексте нужна подстановка {names}', names=', '.join(('{' + v + '}' for v in missing)))
def custom_texts(settings: Mapping[str, Any]) -> Dict[str, str]:
    stored = settings.get(MESSAGES_KEY)
    if not isinstance(stored, dict):
        return {}
    else:
        return {str(k): v for k, v in stored.items() if isinstance(v, str) and v.strip()}
def _listed(settings: Mapping[str, Any], key: str) -> frozenset[str]:
    stored = settings.get(key)
    if isinstance(stored, (list, tuple)):
        return frozenset((str(v) for v in stored))
    else:
        return frozenset()
def messages_off(settings: Mapping[str, Any]) -> list[str]:
    return sorted(_listed(settings, OFF_KEY))
def commands_off(settings: Mapping[str, Any], switchable: Optional[Iterable[str]]=None) -> list[str]:
    listed = _listed(settings, COMMANDS_OFF_KEY)
    if switchable is None:
        return sorted(listed)
    else:
        allowed = set(switchable)
        return sorted((c for c in listed if c in allowed))
def command_is_off(settings: Mapping[str, Any], command: str, switchable: Optional[Iterable[str]]=None) -> bool:
    if switchable is not None and command not in set(switchable):
        return False
    else:
        return command in _listed(settings, COMMANDS_OFF_KEY)
def _mentions(text: str, commands: Iterable[str]) -> bool:
    return any((re.search(re.escape(c) + '(?!\\w)', text) for c in commands))
def _strip_commands(template: str, off: Iterable[str]) -> str:
    off_list = list(off)
    kept = []
    for line in template.splitlines():
        if not _mentions(line, off_list):
            kept.append(line)
            continue
        else:
            sentences = [s for s in re.split('(?<=[.!?])\\s+', line) if s and (not _mentions(s, off_list))]
            if sentences:
                kept.append(' '.join(sentences))
    return '\n'.join(kept).strip()
def _format_template(template: str, values: Mapping[str, object]) -> Optional[str]:
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError, AttributeError):
        return None
def _render(settings: Mapping[str, Any], msg: BuyerMessage, switchable: Iterable[str], values: Mapping[str, object]) -> str:
    if not msg.required and msg.key in _listed(settings, OFF_KEY):
        return ''
    else:
        off = [c for c in switchable if command_is_off(settings, c)]
        own = custom_texts(settings).get(msg.key)
        if own and _problem(own.strip(), msg) is None:
            if not off or not _mentions(own, off):
                formatted = _format_template(own.strip(), values)
                if formatted is not None:
                    return formatted
        template = tr(msg.default)
        if off:
            stripped = _strip_commands(template, off)
            if stripped and _problem(stripped, msg) is None:
                formatted = _format_template(stripped, values)
                if formatted is not None:
                    return formatted
        return _format_template(template, values) or template
def say_without_commands(settings: Mapping[str, Any], msg: BuyerMessage, commands: Iterable[str], **values: object) -> str:
    return _render(settings, msg, commands, values)
def say(settings: Mapping[str, Any], msg: BuyerMessage, **values: object) -> str:
    return _render(settings, msg, msg.commands_switchable, values)
def merge_texts(stored: Mapping[str, Any], incoming: Mapping[str, Any], messages: Iterable[BuyerMessage]) -> Dict[str, str]:
    known = {m.key: m for m in messages}
    result = custom_texts(stored)
    for key, value in incoming.items():
        msg = known.get(key)
        if msg is None:
            continue
        else:
            text = str(value or '').strip()
            if len(text) > MAX_TEXT:
                raise ValueError(tr('Текст сообщения длиннее {limit} символов', limit=MAX_TEXT))
            else:
                if text:
                    problem = _problem(text, msg)
                    if problem:
                        label = msg.label_en if effective_lang() == 'en' else msg.label
                        raise ValueError(f'{label}: {problem}')
                    else:
                        result[key] = text
                else:
                    result.pop(key, None)
    return result
def merge_off(incoming: Iterable[str], messages: Iterable[BuyerMessage]) -> list[str]:
    known = {m.key: m for m in messages}
    wanted = {str(k) for k in incoming}
    for key in sorted(wanted):
        msg = known.get(key)
        if msg is not None and msg.required:
                label = msg.label_en if effective_lang() == 'en' else msg.label
                raise ValueError(tr('«{label}» нельзя отключить: без него заказ не обойтись', label=label))
    return [k for k, m in known.items() if k in wanted and (not m.required)]
def merge_commands_off(incoming: Iterable[str], switchable: Iterable[str]) -> list[str]:
    # ***<module>.merge_commands_off: Failure: Different bytecode
    wanted = {str(c) for c in incoming} | [c for c in switchable if c in wanted]