"""
Вспомогательные функции для проверки подписи Telegram Login Widget
и создания/поиска пользователя Django по данным Telegram.
"""
import hashlib
import hmac
import time
from django.conf import settings
from django.contrib.auth import get_user_model
from .models import TelegramProfile

User = get_user_model()


def verify_telegram_widget_data(data: dict) -> bool:
    """
    Проверяет криптографическую подпись (hash) от Telegram Login Widget.
    Документация Telegram: https://core.telegram.org/widgets/login#checking-authorization
    """
    bot_token = settings.TELEGRAM_BOT_TOKEN
    if not bot_token:
        return False

    received_hash = data.get('hash')
    auth_date = data.get('auth_date')
    if not received_hash or not auth_date:
        return False

    # Проверяем свежесть данных (не старше 24 часов)
    try:
        if time.time() - int(auth_date) > 86400:
            return False
    except (TypeError, ValueError):
        return False

    # Формируем строку проверки из отсортированных полей без 'hash'
    check_items = []
    for key in sorted(data.keys()):
        if key != 'hash' and data[key] not in (None, ''):
            check_items.append(f"{key}={data[key]}")
    data_check_string = "\n".join(check_items)

    # Секретный ключ — SHA256 от токена бота
    secret_key = hashlib.sha256(bot_token.encode('utf-8')).digest()
    calculated_hash = hmac.new(
        secret_key,
        data_check_string.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(calculated_hash, received_hash)


def get_or_create_user_by_telegram(telegram_id: int, username: str = '', first_name: str = ''):
    """
    Находит пользователя по Telegram ID или создаёт нового пользователя Django
    с привязанным TelegramProfile.
    """
    profile = TelegramProfile.objects.select_related('user').filter(telegram_id=telegram_id).first()
    if profile:
        # Обновляем актуальные username/имя при необходимости
        changed = False
        if username and profile.telegram_username != username:
            profile.telegram_username = username
            changed = True
        if first_name and profile.first_name != first_name:
            profile.first_name = first_name
            changed = True
        if changed:
            profile.save(update_fields=['telegram_username', 'first_name'])
        return profile.user

    # Создаём уникальное имя пользователя для Django
    base_username = username.strip() if username else f"tg_{telegram_id}"
    candidate = base_username
    counter = 1
    while User.objects.filter(username=candidate).exists():
        candidate = f"{base_username}_{counter}"
        counter += 1

    user = User.objects.create_user(
        username=candidate,
        first_name=first_name[:150] if first_name else ''
    )
    # Устанавливаем непригодный пароль (пользователь входит через Telegram, при желании может задать пароль позже)
    user.set_unusable_password()
    user.save()

    TelegramProfile.objects.create(
        user=user,
        telegram_id=telegram_id,
        telegram_username=username or '',
        first_name=first_name or ''
    )
    return user
