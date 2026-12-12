# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_schema_forms.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any
def form_has_images(form: Any) -> bool:
    return bool(form.find('input', {'name': 'fields[images]'}) or form.find('div', class_='attachments-box'))
def _form_field_label(el: Any) -> str:
    group = el.find_parent('div', class_='form-group')
    label = group.find('label') if group else None
    return label.get_text(' ', strip=True) if label else ''