"""
Модели приложения tasks:
1. Priority — приоритет задачи (выпадающий список, редактируется в админке).
2. TimePreset — пресет времени на выполнение (редактируется в админке).
3. Task — сама задача с привязкой к пользователю, временем и автоподбором пресета.
4. BotMessage / BotButton — тексты и кнопки интерфейса Telegram-бота, редактируемые в админке.
"""
from django.conf import settings
from django.db import models


class Priority(models.Model):
    """Приоритет задачи, управляемый через админ-панель."""
    BOOTSTRAP_COLORS = [
        ('secondary', 'Серый (secondary)'),
        ('info', 'Голубой (info)'),
        ('primary', 'Синий (primary)'),
        ('warning', 'Жёлтый (warning)'),
        ('danger', 'Красный (danger)'),
        ('success', 'Зелёный (success)'),
    ]

    name = models.CharField(max_length=100, unique=True, verbose_name='Название приоритета')
    order = models.PositiveIntegerField(default=0, verbose_name='Порядок сортировки')
    color = models.CharField(
        max_length=20,
        choices=BOOTSTRAP_COLORS,
        default='secondary',
        verbose_name='Цвет бейджа Bootstrap'
    )

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'Приоритет'
        verbose_name_plural = 'Приоритеты'

    def __str__(self):
        return self.name


class TimePreset(models.Model):
    """
    Пресет времени на выполнение задачи (5, 15, 60 минут, 3 часа, день, два, неделя и др.).
    Полностью редактируется в админке.
    """
    name = models.CharField(max_length=100, unique=True, verbose_name='Название пресета')
    duration_minutes = models.PositiveIntegerField(
        unique=True,
        verbose_name='Длительность (в минутах)'
    )
    # Поле order используется для вывода пресетов «по приоритету» на главной в разделе «Одна рандомная задача по времени»
    order = models.PositiveIntegerField(default=0, verbose_name='Приоритет показа (порядок)')

    class Meta:
        ordering = ['duration_minutes']
        verbose_name = 'Пресет времени'
        verbose_name_plural = 'Пресеты времени'

    def __str__(self):
        return self.name

    @classmethod
    def find_nearest_preset(cls, minutes: int):
        """
        Автоподбор пресета при ручном вводе времени:
        ищет ближайший пресет с длительностью >= указанного количества минут.
        Например: 12 минут -> пресет 15 минут.
        Если введённое время больше всех пресетов — привязывается к самому большому пресету.
        """
        if minutes is None:
            return None
        preset = cls.objects.filter(duration_minutes__gte=minutes).order_by('duration_minutes').first()
        if preset is None:
            preset = cls.objects.order_by('-duration_minutes').first()
        return preset


class Task(models.Model):
    """Модель задачи, изолированная по владельцу (user)."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='tasks',
        verbose_name='Пользователь'
    )
    title = models.CharField(max_length=255, verbose_name='Название задачи')
    description = models.TextField(blank=True, verbose_name='Описание задачи')
    # Фактическое время на выполнение в минутах
    duration_minutes = models.PositiveIntegerField(
        default=15,
        verbose_name='Время на выполнение (мин.)'
    )
    # Привязанный пресет (подбирается автоматически при ручном вводе или выбирается напрямую)
    time_preset = models.ForeignKey(
        TimePreset,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
        verbose_name='Пресет времени'
    )
    priority = models.ForeignKey(
        Priority,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks',
        verbose_name='Приоритет'
    )
    # Отдельный чекбокс «Важная задача» для фильтра «только важные»
    is_important = models.BooleanField(default=False, verbose_name='Важная задача')
    is_done = models.BooleanField(default=False, verbose_name='Готово')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Дата создания')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Дата обновления')

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Задача'
        verbose_name_plural = 'Задачи'

    def __str__(self):
        return self.title

    def human_duration(self) -> str:
        """Возвращает время в удобном для чтения виде (минуты, часы или дни)."""
        mins = self.duration_minutes
        if mins % 1440 == 0 and mins >= 1440:
            days = mins // 1440
            return f"{days} дн."
        if mins % 60 == 0 and mins >= 60:
            hours = mins // 60
            return f"{hours} ч."
        return f"{mins} мин."

    def save(self, *args, **kwargs):
        """
        Перед сохранением автоматически привязываем ближайший пресет с большим или равным временем,
        если он не задан явно или время было изменено вручную.
        """
        if self.duration_minutes is not None:
            matched_preset = TimePreset.find_nearest_preset(self.duration_minutes)
            if matched_preset:
                self.time_preset = matched_preset
        super().save(*args, **kwargs)


class BotMessage(models.Model):
    """
    Текстовые сообщения Telegram-бота, редактируемые через админку Django.
    Позволяет менять приветствия, подсказки и уведомления без перезапуска и правки кода.
    """
    key = models.CharField(max_length=100, unique=True, verbose_name='Ключ сообщения')
    description = models.CharField(max_length=255, blank=True, verbose_name='Где используется')
    text = models.TextField(verbose_name='Текст сообщения')

    class Meta:
        ordering = ['key']
        verbose_name = 'Сообщение Telegram-бота'
        verbose_name_plural = 'Сообщения Telegram-бота'

    def __str__(self):
        return f"{self.key} — {self.description}"

    @classmethod
    def get_text(cls, key: str, default: str = '', **kwargs) -> str:
        """Получает текст из БД по ключу с безопасной подстановкой переменных."""
        obj = cls.objects.filter(key=key).first()
        template = obj.text if obj else default
        if kwargs:
            try:
                return template.format(**kwargs)
            except (KeyError, ValueError):
                return template
        return template


class BotButton(models.Model):
    """
    Кнопки меню Telegram-бота, редактируемые через админку Django.
    """
    key = models.CharField(max_length=100, unique=True, verbose_name='Ключ кнопки')
    label = models.CharField(max_length=100, verbose_name='Текст на кнопке')
    order = models.PositiveIntegerField(default=0, verbose_name='Порядок в меню')
    is_active = models.BooleanField(default=True, verbose_name='Показывать кнопку')

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'Кнопка Telegram-бота'
        verbose_name_plural = 'Кнопки Telegram-бота'

    def __str__(self):
        return f"{self.label} ({self.key})"

    @classmethod
    def get_label(cls, key: str, default: str = '') -> str:
        """Возвращает актуальную подпись кнопки из БД."""
        obj = cls.objects.filter(key=key).first()
        return obj.label if obj else default
