"""Регистрация моделей приложения accounts в админ-панели Django."""
from django.contrib import admin
from .models import TelegramAuthToken, TelegramProfile


@admin.register(TelegramProfile)
class TelegramProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'telegram_id', 'telegram_username', 'bot_only_important', 'created_at')
    search_fields = ('user__username', 'telegram_username', 'telegram_id')
    list_filter = ('bot_only_important',)


@admin.register(TelegramAuthToken)
class TelegramAuthTokenAdmin(admin.ModelAdmin):
    list_display = ('short_code', 'telegram_id', 'is_confirmed', 'is_used', 'created_at')
    list_filter = ('is_confirmed', 'is_used')
    readonly_fields = ('token', 'created_at')
