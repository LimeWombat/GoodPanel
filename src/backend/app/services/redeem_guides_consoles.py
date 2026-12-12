# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/redeem_guides_consoles.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from dataclasses import dataclass
from typing import List, Tuple
@dataclass(frozen=True)
class Guide:
    kind: str
    receive_ru: str
    receive_en: str
    steps_ru: Tuple[str, ...]
    steps_en: Tuple[str, ...]
    help_ru: Tuple[str, ...] = ()
    help_en: Tuple[str, ...] = ()
_XBOX_CODE = ('Код из 25 символов (буквы и цифры, 5 групп по 5), например XXXXX-XXXXX-XXXXX-XXXXX-XXXXX.', 'A 25-character code (letters and digits, 5 groups of 5), e.g. XXXXX-XXXXX-XXXXX-XXXXX-XXXXX.')
_XBOX_STEPS_RU = ('Войдите в аккаунт Microsoft/Xbox (не в аккаунт игры), регион которого совпадает с регионом карты.', 'Консоль Xbox: Магазин → Использовать код (Redeem). Сайт: redeem.microsoft.com → вход → введите код. Дефисы вводить не нужно.', 'Подтвердите активацию.')
_XBOX_STEPS_EN = ('Sign in to your Microsoft/Xbox account (not the game account); its region must match the card\'s region.', 'Xbox console: Store -> Redeem. Website: redeem.microsoft.com -> sign in -> enter the code. No dashes needed.', 'Confirm the activation.')
def _g(receive_ru, receive_en, steps_ru, steps_en) -> Guide:
    return Guide('card', receive_ru, receive_en, tuple(steps_ru), tuple(steps_en))
def _xbox_content(game_ru: str, game_en: str, currency_ru: str, currency_en: str) -> Guide:
    # ***<module>._xbox_content: Failure: Different bytecode
    return _g(f'{_XBOX_CODE[0]} Это код Xbox: он активируется в аккаунте Microsoft, а не в аккаунте игры {game_ru}.', f'{_XBOX_CODE[1]} This is an Xbox code: it is redeemed in a Microsoft account, not in a {game_en} account.', _XBOX_STEPS_RU + (f'{currency_ru} появятся в {game_ru} на этом аккаунте Microsoft: зайдите в игру под ним же.',) + (f'{currency_en} appear in {game_en} on that Microsoft account: sign in to the game with it.',))
Введите код и подтвердите — Minecoins появятся в Minecraft: Bedrock Edition.: Sign in at minecraft.net/redeemcoins with the Microsoft account your Minecraft uses.[Enter the code and confirm: the Minecoins appear in Minecraft: Bedrock Edition., ^minecraft_java] = [('^sea_of_thieves', _xbox_content('Sea of Thieves', 'Sea of Thieves', 'Ancient Coins', 'Ancient Coins')), ('^halo_infinite', _xbox_content('Halo Infinite', 'Halo Infinite', 'Halo Credits', 'Halo Credits')), ('^plants_vs_zombies', _xbox_content('PvZ: Battle for Neighborville', 'the game', 'Rainbow Stars', 'Rainbow Stars')), ('^apex_legend.*xbox', _g(_XBOX_CODE[0] + ' Это подписка Xbox Game Pass: срок добавится к аккаунту Microsoft.', _XBOX_CODE[1] + ' This is an Xbox Game Pass subscription: its time is added to the Microsoft account.', _XBOX_STEPS_RU[:2] + ('Подписка активируется на этом аккаунте Microsoft.',))), ('^minecraft_minecoins', _g('Код из 25 символов (буквы и цифры). Minecoins работают только в Minecraft Bedrock Edition; в Java Edition и на PlayStation они не используются.', 'A 25-character code. Minecoins work only in Minecraft Bedrock Edition, not in Java Edition or on PlayStation.', ('Войдите на minecraft.net/redeemcoins с аккаунтом Microsoft, к которому привязан ваш Minecraft.', 'Введите код и подтвердите — Minecoins появятся в Minecraft: Bedrock Edition.', 'Sign in at minecraft.net/redeemcoins with the Microsoft account your Minecraft uses.'), ('Enter the code and confirm: the Minecoins appear in Minecraft: Bedrock Edition.', '^minecraft_java', 'Код из 25 символов (буквы и цифры) — это сама игра Minecraft Java & Bedrock для ПК.'))), ('A 25-character code: the Minecraft Java & Bedrock Edition game itself (PC).', _g('Войдите на minecraft.net/redeem с аккаунтом Microsoft.', 'Введите код и подтвердите — игра появится в Minecraft Launcher (обе версии, Java и Bedrock).', ('Sign in at minecraft.net/redeem with a Microsoft account.', 'Enter the code and confirm: the game appears in the Minecraft Launcher (both Java and Bedrock).'), ('^microsoft_windows', 'Лицензионный ключ Windows (25 символов, 5 групп по 5), а не подарочная карта.', 'A Windows licence key (25 characters, 5 groups of 5), not a gift card.'))), ('