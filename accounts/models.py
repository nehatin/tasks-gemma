"""
Модели приложения accounts:
- TelegramProfile: связь пользователя Django с аккаунтом Telegram и персональный фильтр «только важные» для бота.
- TelegramAuthToken: одноразовый токен и короткий код для авторизации через бота (deep-link или /login код).
"""
import secrets
import uuid
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone


def generate_short_code():
    """Генерирует короткий 6-символьный код в верхнем регистре для ручного ввода в боте."""
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    return ''.join(secrets.choice(alphabet) for _ in range(6))


class TelegramProfile(models.Model):
    """Профиль привязки пользователя к Telegram."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_profile',
        verbose_name='Пользователь'
    )
    telegram_id = models.BigIntegerField(
        unique=True,
        verbose_name='Telegram ID'
    )
    telegram_username = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Username в Telegram'
    )
    first_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Имя в Telegram'
    )
    # Состояние переключателя «только важные» в Telegram-боте
    bot_only_important = models.BooleanField(
        default=False,
        verbose_name='В боте: только важные'
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата привязки')

    class Meta:
        verbose_name = 'Telegram-профиль'
        verbose_name_plural = 'Telegram-профили'

    def __str__(self):
        uname = f"@{self.telegram_username}" if self.telegram_username else str(self.telegram_id)
        return f"{self.user.username} ({uname})"


class TelegramAuthToken(models.Model):
    """
    Одноразовый токен для входа на сайт через Telegram-бота (работает без домена и HTTPS).
    Пользователь переходит по deep-link (/start auth_<token>) или отправляет боту /login <short_code>.
    """
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, verbose_name='UUID токен')
    short_code = models.CharField(
        max_length=12,
        default=generate_short_code,
        unique=True,
        verbose_name='Короткий код'
    )
    # Если пользователь уже авторизован на сайте и хочет привязать Telegram
    user_to_link = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='telegram_link_tokens',
        verbose_name='Пользователь для привязки'
    )
    # Данные, которые заполняет бот после подтверждения пользователем
    telegram_id = models.BigIntegerField(null=True, blank=True, verbose_name='Telegram ID')
    telegram_username = models.CharField(max_length=150, blank=True, verbose_name='Username')
    telegram_first_name = models.CharField(max_length=150, blank=True, verbose_name='Имя')
    is_confirmed = models.BooleanField(default=False, verbose_name='Подтверждён в боте')
    is_used = models.BooleanField(default=False, verbose_name='Использован для входа')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создан')

    class Meta:
        verbose_name = 'Токен входа через Telegram'
        verbose_name_plural = 'Токены входа через Telegram'

    def is_expired(self) -> bool:
        """Токен действителен 10 минут с момента создания."""
        return timezone.now() > self.created_at + timedelta(minutes=10)

    def __str__(self):
        return f"{self.short_code} ({'OK' if self.is_confirmed else 'Ожидает'})"
