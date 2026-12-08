"""
Telegram-бот для проекта todo на базе python-telegram-bot (режим polling, без webhook).
Дублирует основной интерфейс сайта:
- авторизация на сайте через /start auth_<token> или /login <CODE>;
- создание задачи (название, описание, время в минутах/днях или пресет, приоритет, важность);
- просмотр пресетов с 5 случайными задачами;
- «Одна рандомная задача по времени» (пресеты по приоритету);
- подбор 2 случайных задач (пресеты от коротких к долгим);
- кнопка «только важные»;
- просмотр задачи, удаление, изменение времени и редактирование текста.

Все тексты и подписи кнопок подтягиваются из моделей BotMessage и BotButton (редактируются в админке).
Запуск: python manage.py runbot
"""
import logging
import re
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)
from accounts.models import TelegramAuthToken, TelegramProfile
from accounts.telegram_auth import get_or_create_user_by_telegram
from tasks.models import BotButton, BotMessage, Priority, Task, TimePreset

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Состояния диалога создания задачи
ASK_TITLE, ASK_DESC, ASK_TIME, ASK_PRIORITY, ASK_IMPORTANT = range(5)
# Состояние редактирования текста или времени существующей задачи
EDIT_TASK_TEXT, EDIT_TASK_TIME = range(10, 12)


# --- Вспомогательные синхронные функции для работы с ORM через sync_to_async ---

@sync_to_async
def db_get_or_create_user(tg_user):
    """Возвращает пользователя Django и его TelegramProfile."""
    user = get_or_create_user_by_telegram(
        telegram_id=tg_user.id,
        username=tg_user.username or '',
        first_name=tg_user.first_name or ''
    )
    profile = TelegramProfile.objects.get(user=user)
    return user, profile


@sync_to_async
def db_confirm_auth_token(token_or_code: str, tg_user, is_uuid: bool = True) -> bool:
    """Подтверждает одноразовый токен авторизации для веб-сайта."""
    qs = TelegramAuthToken.objects.filter(is_used=False)
    if is_uuid:
        auth_obj = qs.filter(token=token_or_code).first()
    else:
        auth_obj = qs.filter(short_code=token_or_code.upper()).first()

    if not auth_obj or auth_obj.is_expired():
        return False

    auth_obj.telegram_id = tg_user.id
    auth_obj.telegram_username = tg_user.username or ''
    auth_obj.telegram_first_name = tg_user.first_name or ''
    auth_obj.is_confirmed = True
    auth_obj.save(update_fields=['telegram_id', 'telegram_username', 'telegram_first_name', 'is_confirmed'])
    return True


@sync_to_async
def db_get_msg(key: str, default: str = '', **kwargs) -> str:
    return BotMessage.get_text(key, default=default, **kwargs)


@sync_to_async
def db_get_main_keyboard(only_important: bool) -> ReplyKeyboardMarkup:
    """Строит главное меню с текстами кнопок из админнки Django."""
    btn_create = BotButton.get_label('btn_create', '➕ Новая задача')
    btn_one = BotButton.get_label('btn_one_random', '🎲 1 случайная по времени')
    btn_two = BotButton.get_label('btn_two_random', '⏱ 2 случайные (от коротких)')
    btn_five = BotButton.get_label('btn_five_by_preset', '📋 Пресеты (по 5 задач)')
    base_imp = BotButton.get_label('btn_important_toggle', '⭐ Только важные')
    btn_imp = f"{base_imp}: ВКЛ" if only_important else f"{base_imp}: ВЫКЛ"
    btn_all = BotButton.get_label('btn_all_tasks', '🗂 Все мои задачи')

    keyboard = [
        [KeyboardButton(btn_create), KeyboardButton(btn_imp)],
        [KeyboardButton(btn_one), KeyboardButton(btn_two)],
        [KeyboardButton(btn_five), KeyboardButton(btn_all)],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


@sync_to_async
def db_get_button_labels() -> dict:
    return {
        'create': BotButton.get_label('btn_create', '➕ Новая задача'),
        'one': BotButton.get_label('btn_one_random', '🎲 1 случайная по времени'),
        'two': BotButton.get_label('btn_two_random', '⏱ 2 случайные (от коротких)'),
        'five': BotButton.get_label('btn_five_by_preset', '📋 Пресеты (по 5 задач)'),
        'imp': BotButton.get_label('btn_important_toggle', '⭐ Только важные'),
        'all': BotButton.get_label('btn_all_tasks', '🗂 Все мои задачи'),
    }


@sync_to_async
def db_toggle_important(tg_id: int) -> bool:
    profile = TelegramProfile.objects.get(telegram_id=tg_id)
    profile.bot_only_important = not profile.bot_only_important
    profile.save(update_fields=['bot_only_important'])
    return profile.bot_only_important


@sync_to_async
def db_list_presets(by_priority: bool = False):
    if by_priority:
        return list(TimePreset.objects.order_by('order', 'duration_minutes'))
    return list(TimePreset.objects.order_by('duration_minutes'))


@sync_to_async
def db_list_priorities():
    return list(Priority.objects.order_by('order', 'id'))


@sync_to_async
def db_create_task(tg_id: int, data: dict) -> Task:
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    return Task.objects.create(
        user=profile.user,
        title=data['title'],
        description=data.get('description', ''),
        duration_minutes=data['duration_minutes'],
        priority_id=data.get('priority_id'),
        is_important=data.get('is_important', False),
    )


@sync_to_async
def db_get_random_tasks(tg_id: int, preset_id: int, limit: int, respect_important: bool = True):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    qs = Task.objects.filter(user=profile.user, time_preset_id=preset_id, is_done=False)
    if respect_important and profile.bot_only_important:
        qs = qs.filter(is_important=True)
    return list(qs.select_related('priority', 'time_preset').order_by('?')[:limit])


@sync_to_async
def db_get_preset_tasks(tg_id: int, preset_id: int):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    qs = Task.objects.filter(user=profile.user, time_preset_id=preset_id)
    if profile.bot_only_important:
        qs = qs.filter(is_important=True)
    return list(qs.select_related('priority', 'time_preset'))


@sync_to_async
def db_get_all_tasks(tg_id: int):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    qs = Task.objects.filter(user=profile.user)
    if profile.bot_only_important:
        qs = qs.filter(is_important=True)
    return list(qs.select_related('priority', 'time_preset')[:20])


@sync_to_async
def db_get_task(tg_id: int, task_id: int):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    return Task.objects.select_related('priority', 'time_preset').filter(
        user=profile.user, pk=task_id
    ).first()


@sync_to_async
def db_delete_task(tg_id: int, task_id: int) -> bool:
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    deleted, _ = Task.objects.filter(user=profile.user, pk=task_id).delete()
    return deleted > 0


@sync_to_async
def db_toggle_done(tg_id: int, task_id: int):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    task = Task.objects.filter(user=profile.user, pk=task_id).first()
    if task:
        task.is_done = not task.is_done
        task.save(update_fields=['is_done'])
    return task


@sync_to_async
def db_update_task_time(tg_id: int, task_id: int, minutes: int):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    task = Task.objects.filter(user=profile.user, pk=task_id).first()
    if task:
        task.duration_minutes = minutes
        task.save()
    return task


@sync_to_async
def db_update_task_text(tg_id: int, task_id: int, new_title: str, new_desc: str):
    profile = TelegramProfile.objects.select_related('user').get(telegram_id=tg_id)
    task = Task.objects.filter(user=profile.user, pk=task_id).first()
    if task:
        task.title = new_title
        task.description = new_desc
        task.save(update_fields=['title', 'description'])
    return task


def parse_duration_input(text: str):
    """
    Парсит ввод времени от пользователя:
    - '12' или '12м' -> 12 минут
    - '2д' или '2 д' -> 2 * 1440 минут
    - '3ч' -> 3 * 60 минут
    """
    cleaned = text.strip().lower()
    match = re.match(r'^(\d+)\s*(м|мин|д|дн|дня|дней|ч|час|часа|часов)?$', cleaned)
    if not match:
        return None
    val = int(match.group(1))
    if val <= 0:
        return None
    unit = match.group(2) or 'м'
    if unit.startswith('д'):
        return val * 1440
    if unit.startswith('ч'):
        return val * 60
    return val


def format_task_card(task: Task) -> str:
    """Форматирует карточку задачи для Telegram."""
    status = '✅ Готово' if task.is_done else '⏳ В работе'
    imp = '⭐ Важная' if task.is_important else 'Обычная'
    prio = task.priority.name if task.priority else 'Без приоритета'
    preset_name = task.time_preset.name if task.time_preset else '—'
    desc = task.description or 'Нет описания'
    return (
        f"📌 *{task.title}*\n"
        f"Статус: {status} | {imp}\n"
        f"Приоритет: {prio}\n"
        f"Время: {task.human_duration()} (пресет: {preset_name})\n"
        f"Создана: {timezone.localtime(task.created_at).strftime('%d.%m.%Y %H:%M')}\n\n"
        f"📝 {desc}"
    )


def task_actions_keyboard(task_id: int, is_done: bool) -> InlineKeyboardMarkup:
    """Кнопки управления задачей под её карточкой."""
    done_label = '↩️ Вернуть в работу' if is_done else '✅ Выполнено'
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(done_label, callback_data=f"task_done:{task_id}"),
            InlineKeyboardButton('⏱ Изменить время', callback_data=f"task_time:{task_id}"),
        ],
        [
            InlineKeyboardButton('✏️ Редактировать текст', callback_data=f"task_edit:{task_id}"),
            InlineKeyboardButton('🗑 Удалить', callback_data=f"task_del:{task_id}"),
        ]
    ])


# --- Обработчики команд ---

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    user, profile = await db_get_or_create_user(tg_user)
    keyboard = await db_get_main_keyboard(profile.bot_only_important)

    # Проверяем deep-link вида /start auth_<uuid>
    if context.args and context.args[0].startswith('auth_'):
        token_str = context.args[0][5:]
        ok = await db_confirm_auth_token(token_str, tg_user, is_uuid=True)
        if ok:
            msg = await db_get_msg(
                'auth_confirmed',
                'Авторизация для сайта подтверждена! Вернитесь в браузер.'
            )
        else:
            msg = await db_get_msg('auth_invalid', 'Код устарел или неверен.')
        await update.message.reply_text(msg, reply_markup=keyboard)
        return

    welcome = await db_get_msg(
        'welcome',
        'Привет, {name}! Выберите действие в меню.',
        name=tg_user.first_name or user.username
    )
    await update.message.reply_text(welcome, reply_markup=keyboard)


async def cmd_login_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение входа на сайте по короткому коду: /login ABC123."""
    tg_user = update.effective_user
    await db_get_or_create_user(tg_user)
    if not context.args:
        await update.message.reply_text('Использование: /login КОД_С_САЙТА')
        return
    ok = await db_confirm_auth_token(context.args[0], tg_user, is_uuid=False)
    if ok:
        msg = await db_get_msg('auth_confirmed', 'Авторизация для сайта подтверждена!')
    else:
        msg = await db_get_msg('auth_invalid', 'Код не найден или истёк.')
    await update.message.reply_text(msg)


# --- Диалог создания задачи ---

async def new_task_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await db_get_or_create_user(update.effective_user)
    msg = await db_get_msg('ask_title', 'Введите название новой задачи:')
    await update.message.reply_text(msg)
    return ASK_TITLE


async def new_task_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['new_task'] = {'title': update.message.text.strip()}
    msg = await db_get_msg('ask_description', 'Введите описание (или «-», чтобы пропустить):')
    await update.message.reply_text(msg)
    return ASK_DESC


async def new_task_desc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    context.user_data['new_task']['description'] = '' if text == '-' else text

    presets = await db_list_presets()
    buttons = [
        [InlineKeyboardButton(p.name, callback_data=f"new_preset:{p.duration_minutes}")]
        for p in presets
    ]
    msg = await db_get_msg(
        'ask_duration',
        'Выберите пресет или отправьте время вручную (например: 12 или 2д):'
    )
    await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(buttons))
    return ASK_TIME


async def new_task_time_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    minutes = int(query.data.split(':')[1])
    context.user_data['new_task']['duration_minutes'] = minutes
    return await _ask_priority(query.message)


async def new_task_time_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    minutes = parse_duration_input(update.message.text)
    if minutes is None:
        await update.message.reply_text('Неверный формат. Введите число минут (например, 12) или дней (2д).')
        return ASK_TIME
    context.user_data['new_task']['duration_minutes'] = minutes
    return await _ask_priority(update.message)


async def _ask_priority(message):
    priorities = await db_list_priorities()
    buttons = [[InlineKeyboardButton(p.name, callback_data=f"new_prio:{p.id}")] for p in priorities]
    buttons.append([InlineKeyboardButton('Без приоритета', callback_data="new_prio:0")])
    msg = await db_get_msg('ask_priority', 'Выберите приоритет:')
    await message.reply_text(msg, reply_markup=InlineKeyboardMarkup(buttons))
    return ASK_PRIORITY


async def new_task_priority(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    prio_id = int(query.data.split(':')[1])
    context.user_data['new_task']['priority_id'] = prio_id if prio_id > 0 else None

    msg = await db_get_msg('ask_important', 'Это важная задача?')
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton('⭐ Да, важная', callback_data='new_imp:1'),
        InlineKeyboardButton('Обычная', callback_data='new_imp:0'),
    ]])
    await query.message.reply_text(msg, reply_markup=kb)
    return ASK_IMPORTANT


async def new_task_important(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    is_imp = query.data.split(':')[1] == '1'
    data = context.user_data['new_task']
    data['is_important'] = is_imp

    task = await db_create_task(update.effective_user.id, data)
    preset_name = task.time_preset.name if task.time_preset else '—'
    msg = await db_get_msg(
        'task_created',
        'Задача «{title}» создана! Время: {duration} (пресет: {preset}).',
        title=task.title,
        duration=task.human_duration(),
        preset=preset_name,
    )
    await query.message.reply_text(msg)
    return ConversationHandler.END


async def cancel_conv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text('Действие отменено.')
    return ConversationHandler.END


# --- Навигация по меню и пресетам ---

async def handle_menu_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    tg_user = update.effective_user
    _, profile = await db_get_or_create_user(tg_user)
    labels = await db_get_button_labels()

    if text == labels['create']:
        return await new_task_start(update, context)

    if text.startswith(labels['imp']):
        new_state = await db_toggle_important(tg_user.id)
        kb = await db_get_main_keyboard(new_state)
        state_text = 'включён (показываются только важные)' if new_state else 'выключен (все задачи)'
        await update.message.reply_text(f'Режим «Только важные» {state_text}.', reply_markup=kb)
        return

    if text == labels['one']:
        presets = await db_list_presets(by_priority=True)
        kb = [[InlineKeyboardButton(f"🎲 {p.name}", callback_data=f"one_rand:{p.id}")] for p in presets]
        await update.message.reply_text(
            'Одна рандомная задача по времени (пресеты по приоритету):',
            reply_markup=InlineKeyboardMarkup(kb)
        )
        return

    if text == labels['two']:
        presets = await db_list_presets(by_priority=False)
        kb = [[InlineKeyboardButton(f"⏱ {p.name}", callback_data=f"two_rand:{p.id}")] for p in presets]
        await update.message.reply_text(
            '2 случайные задачи (от коротких к долгим):',
            reply_markup=InlineKeyboardMarkup(kb)
        )
        return

    if text == labels['five']:
        presets = await db_list_presets(by_priority=False)
        for p in presets:
            tasks = await db_get_random_tasks(tg_user.id, p.id, limit=5)
            kb = [[InlineKeyboardButton(t.title, callback_data=f"view_task:{t.id}")] for t in tasks]
            kb.append([InlineKeyboardButton(f"📂 Все задачи ({p.name})", callback_data=f"all_preset:{p.id}")])
            await update.message.reply_text(
                f"*{p.name}* — до 5 случайных задач:",
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup(kb)
            )
        return

    if text == labels['all']:
        tasks = await db_get_all_tasks(tg_user.id)
        if not tasks:
            msg = await db_get_msg('empty_tasks', 'Задач пока нет.')
            await update.message.reply_text(msg)
            return
        kb = [
            [InlineKeyboardButton(f"{'✅' if t.is_done else '⏳'} {t.title}", callback_data=f"view_task:{t.id}")]
            for t in tasks
        ]
        await update.message.reply_text('Ваши задачи (последние 20):', reply_markup=InlineKeyboardMarkup(kb))


# --- Callback-обработчики задач и пресетов ---

async def handle_callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    tg_id = update.effective_user.id

    if data.startswith('one_rand:'):
        preset_id = int(data.split(':')[1])
        tasks = await db_get_random_tasks(tg_id, preset_id, limit=1, respect_important=True)
        if not tasks:
            await query.message.reply_text(await db_get_msg('empty_tasks', 'Подходящих задач нет.'))
            return
        t = tasks[0]
        await query.message.reply_text(
            format_task_card(t),
            parse_mode='Markdown',
            reply_markup=task_actions_keyboard(t.id, t.is_done)
        )

    elif data.startswith('two_rand:'):
        preset_id = int(data.split(':')[1])
        tasks = await db_get_random_tasks(tg_id, preset_id, limit=2, respect_important=True)
        if not tasks:
            await query.message.reply_text(await db_get_msg('empty_tasks', 'Подходящих задач нет.'))
            return
        for t in tasks:
            await query.message.reply_text(
                format_task_card(t),
                parse_mode='Markdown',
                reply_markup=task_actions_keyboard(t.id, t.is_done)
            )

    elif data.startswith('all_preset:'):
        preset_id = int(data.split(':')[1])
        tasks = await db_get_preset_tasks(tg_id, preset_id)
        if not tasks:
            await query.message.reply_text(await db_get_msg('empty_tasks', 'Задач в этом пресете нет.'))
            return
        kb = [
            [InlineKeyboardButton(f"{'✅' if t.is_done else '⏳'} {t.title}", callback_data=f"view_task:{t.id}")]
            for t in tasks
        ]
        await query.message.reply_text('Все задачи выбранного промежутка:', reply_markup=InlineKeyboardMarkup(kb))

    elif data.startswith('view_task:'):
        task_id = int(data.split(':')[1])
        t = await db_get_task(tg_id, task_id)
        if not t:
            await query.message.reply_text('Задача не найдена.')
            return
        await query.message.reply_text(
            format_task_card(t),
            parse_mode='Markdown',
            reply_markup=task_actions_keyboard(t.id, t.is_done)
        )

    elif data.startswith('task_done:'):
        task_id = int(data.split(':')[1])
        t = await db_toggle_done(tg_id, task_id)
        if t:
            await query.edit_message_text(
                format_task_card(t),
                parse_mode='Markdown',
                reply_markup=task_actions_keyboard(t.id, t.is_done)
            )

    elif data.startswith('task_del:'):
        task_id = int(data.split(':')[1])
        ok = await db_delete_task(tg_id, task_id)
        if ok:
            await query.edit_message_text('🗑 Задача удалена.')


# --- Диалоги редактирования текста и времени задачи ---

async def edit_task_text_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data['edit_task_id'] = int(query.data.split(':')[1])
    await query.message.reply_text(
        'Отправьте новый текст в формате:\n`Новое название | Новое описание`\n(или просто новое название).',
        parse_mode='Markdown'
    )
    return EDIT_TASK_TEXT


async def edit_task_text_save(update: Update, context: ContextTypes.DEFAULT_TYPE):
    task_id = context.user_data.get('edit_task_id')
    raw = update.message.text.strip()
    if '|' in raw:
        title, desc = [part.strip() for part in raw.split('|', 1)]
    else:
        title, desc = raw, ''
    t = await db_update_task_text(update.effective_user.id, task_id, title, desc)
    if t:
        await update.message.reply_text(
            format_task_card(t),
            parse_mode='Markdown',
            reply_markup=task_actions_keyboard(t.id, t.is_done)
        )
    return ConversationHandler.END


async def edit_task_time_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data['edit_task_id'] = int(query.data.split(':')[1])
    await query.message.reply_text('Введите новое время (например: 15, 45м, 3ч или 2д):')
    return EDIT_TASK_TIME


async def edit_task_time_save(update: Update, context: ContextTypes.DEFAULT_TYPE):
    minutes = parse_duration_input(update.message.text)
    if minutes is None:
        await update.message.reply_text('Неверный формат времени. Попробуйте снова (например: 20 или 1д).')
        return EDIT_TASK_TIME
    task_id = context.user_data.get('edit_task_id')
    t = await db_update_task_time(update.effective_user.id, task_id, minutes)
    if t:
        await update.message.reply_text(
            format_task_card(t),
            parse_mode='Markdown',
            reply_markup=task_actions_keyboard(t.id, t.is_done)
        )
    return ConversationHandler.END


class Command(BaseCommand):
    help = 'Запускает Telegram-бота в режиме polling (без webhook).'

    def handle(self, *args, **options):
        token = settings.TELEGRAM_BOT_TOKEN
        if not token:
            self.stderr.write(self.style.ERROR('Укажите TELEGRAM_BOT_TOKEN в файле .env!'))
            return

        app = Application.builder().token(token).build()

        # Диалог создания задачи
        create_conv = ConversationHandler(
            entry_points=[
                CommandHandler('new', new_task_start),
                MessageHandler(filters.Regex('^➕ '), new_task_start),
            ],
            states={
                ASK_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, new_task_title)],
                ASK_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, new_task_desc)],
                ASK_TIME: [
                    CallbackQueryHandler(new_task_time_callback, pattern='^new_preset:'),
                    MessageHandler(filters.TEXT & ~filters.COMMAND, new_task_time_text),
                ],
                ASK_PRIORITY: [CallbackQueryHandler(new_task_priority, pattern='^new_prio:')],
                ASK_IMPORTANT: [CallbackQueryHandler(new_task_important, pattern='^new_imp:')],
            },
            fallbacks=[CommandHandler('cancel', cancel_conv)],
        )

        # Диалог редактирования текста задачи
        edit_text_conv = ConversationHandler(
            entry_points=[CallbackQueryHandler(edit_task_text_start, pattern='^task_edit:')],
            states={
                EDIT_TASK_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_task_text_save)],
            },
            fallbacks=[CommandHandler('cancel', cancel_conv)],
        )

        # Диалог изменения времени задачи
        edit_time_conv = ConversationHandler(
            entry_points=[CallbackQueryHandler(edit_task_time_start, pattern='^task_time:')],
            states={
                EDIT_TASK_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_task_time_save)],
            },
            fallbacks=[CommandHandler('cancel', cancel_conv)],
        )

        app.add_handler(CommandHandler('start', cmd_start))
        app.add_handler(CommandHandler('login', cmd_login_code))
        app.add_handler(create_conv)
        app.add_handler(edit_text_conv)
        app.add_handler(edit_time_conv)
        app.add_handler(CallbackQueryHandler(handle_callbacks))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu_text))

        self.stdout.write(self.style.SUCCESS('Telegram-бот запущен (polling)...'))
        app.run_polling()
