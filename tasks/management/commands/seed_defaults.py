"""
Команда для начального заполнения базы данных:
- пресеты времени (5, 15, 60 минут, 3 часа, день, два, неделя);
- базовые приоритеты;
- стандартные тексты и кнопки Telegram-бота (чтобы их можно было сразу редактировать в админке).
Запуск: python manage.py seed_defaults
"""
from django.core.management.base import BaseCommand
from tasks.models import BotButton, BotMessage, Priority, TimePreset


class Command(BaseCommand):
    help = 'Создаёт стандартные пресеты времени, приоритеты и настройки интерфейса Telegram-бота.'

    def handle(self, *args, **options):
        presets = [
            ('5 минут', 5, 1),
            ('15 минут', 15, 2),
            ('60 минут', 60, 3),
            ('3 часа', 180, 4),
            ('День', 1440, 5),
            ('Два дня', 2880, 6),
            ('Неделя', 10080, 7),
        ]
        for name, minutes, order in presets:
            TimePreset.objects.get_or_create(
                duration_minutes=minutes,
                defaults={'name': name, 'order': order}
            )

        priorities = [
            ('Низкий', 1, 'secondary'),
            ('Средний', 2, 'info'),
            ('Высокий', 3, 'warning'),
            ('Срочный', 4, 'danger'),
        ]
        for name, order, color in priorities:
            Priority.objects.get_or_create(
                name=name,
                defaults={'order': order, 'color': color}
            )

        bot_messages = [
            ('welcome', 'Приветствие при /start', 'Привет, {name}! Я бот управления задачами Todo. Выберите действие в меню ниже.'),
            ('auth_confirmed', 'Подтверждение входа на сайте', 'Авторизация для сайта подтверждена! Можете вернуться в браузер — вход выполнится автоматически.'),
            ('auth_invalid', 'Неверный или просроченный код входа', 'Код авторизации не найден или устарел. Запросите новый код на странице входа.'),
            ('empty_tasks', 'Когда задач нет', 'По вашему запросу подходящих задач пока нет.'),
            ('ask_title', 'Создание задачи: шаг 1 (название)', 'Введите название новой задачи:'),
            ('ask_description', 'Создание задачи: шаг 2 (описание)', 'Введите описание задачи (или отправьте «-», чтобы пропустить):'),
            ('ask_duration', 'Создание задачи: шаг 3 (время)', 'Выберите пресет времени или введите число (например: «12» или «2д»):'),
            ('ask_priority', 'Создание задачи: шаг 4 (приоритет)', 'Выберите приоритет задачи:'),
            ('ask_important', 'Создание задачи: шаг 5 (важность)', 'Это важная задача?'),
            ('task_created', 'Задача успешно создана', 'Задача «{title}» создана! Время: {duration} (пресет: {preset}).'),
        ]
        for key, desc, text in bot_messages:
            BotMessage.objects.get_or_create(
                key=key,
                defaults={'description': desc, 'text': text}
            )

        bot_buttons = [
            ('btn_create', '➕ Новая задача', 1),
            ('btn_one_random', '🎲 1 случайная по времени', 2),
            ('btn_two_random', '⏱ 2 случайные (от коротких)', 3),
            ('btn_five_by_preset', '📋 Пресеты (по 5 задач)', 4),
            ('btn_important_toggle', '⭐ Только важные', 5),
            ('btn_all_tasks', '🗂 Все мои задачи', 6),
        ]
        for key, label, order in bot_buttons:
            BotButton.objects.get_or_create(
                key=key,
                defaults={'label': label, 'order': order, 'is_active': True}
            )

        self.stdout.write(self.style.SUCCESS('Начальные данные успешно загружены!'))
