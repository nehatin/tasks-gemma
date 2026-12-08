"""Настройка админ-панели Django для управления задачами, приоритетами, пресетами и интерфейсом бота."""
from django.contrib import admin
from .models import BotButton, BotMessage, Priority, Task, TimePreset


@admin.register(Priority)
class PriorityAdmin(admin.ModelAdmin):
    list_display = ('name', 'order', 'color')
    list_editable = ('order', 'color')
    search_fields = ('name',)


@admin.register(TimePreset)
class TimePresetAdmin(admin.ModelAdmin):
    list_display = ('name', 'duration_minutes', 'order')
    list_editable = ('duration_minutes', 'order')
    ordering = ('duration_minutes',)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'user', 'duration_minutes', 'time_preset',
        'priority', 'is_important', 'is_done', 'created_at'
    )
    list_filter = ('is_important', 'is_done', 'priority', 'time_preset', 'user')
    search_fields = ('title', 'description', 'user__username')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(BotMessage)
class BotMessageAdmin(admin.ModelAdmin):
    list_display = ('key', 'description', 'text')
    search_fields = ('key', 'description', 'text')


@admin.register(BotButton)
class BotButtonAdmin(admin.ModelAdmin):
    list_display = ('key', 'label', 'order', 'is_active')
    list_editable = ('label', 'order', 'is_active')
