"""
Представления (views) приложения tasks.
Все выборки строго фильтруются по текущему авторизованному пользователю (request.user).
Поддерживается глобальный переключатель фильтра «только важные» через GET-параметр ?important=1
или сохранение состояния в сессии пользователя.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .forms import TaskCreateForm, TaskDurationForm, TaskTextEditForm
from .models import Task, TimePreset


def _is_important_filter_active(request) -> bool:
    """
    Определяет, активен ли режим «только важные».
    Если передан ?important=1 или ?important=0 — обновляет состояние в сессии.
    """
    param = request.GET.get('important')
    if param == '1':
        request.session['only_important'] = True
    elif param == '0':
        request.session['only_important'] = False
    return bool(request.session.get('only_important', False))


@login_required
def home_view(request):
    """
    Главная страница:
    1. Раздел «Одна рандомная задача по времени»: пресеты по приоритету (order), каждый — ссылка на 1 случайную задачу.
    2. Раздел «Пресеты времени и 5 случайных задач»: пресет (ссылка на полный список) + до 5 случайных задач (ссылки на описание).
    3. Раздел «От коротких к долгим (по 2 случайные задачи)»: ссылки от коротких к долгим.
    """
    only_important = _is_important_filter_active(request)

    # Базовый queryset незавершённых задач текущего пользователя
    base_qs = Task.objects.filter(user=request.user, is_done=False).select_related('priority', 'time_preset')
    if only_important:
        base_qs = base_qs.filter(is_important=True)

    # 1. Пресеты «по приоритету» (поле order) для раздела «Одна рандомная задача по времени»
    presets_by_priority = TimePreset.objects.order_by('order', 'duration_minutes')

    # 2. Пресеты от коротких к долгим (duration_minutes) для 5 случайных задач и ссылок на 2 случайные задачи
    presets_short_to_long = TimePreset.objects.order_by('duration_minutes')

    presets_with_five_tasks = []
    for preset in presets_short_to_long:
        # order_by('?') в PostgreSQL выбирает до 5 случайных задач для этого пресета
        random_five = list(base_qs.filter(time_preset=preset).order_by('?')[:5])
        presets_with_five_tasks.append({
            'preset': preset,
            'tasks': random_five,
        })

    return render(request, 'tasks/home.html', {
        'only_important': only_important,
        'presets_by_priority': presets_by_priority,
        'presets_short_to_long': presets_short_to_long,
        'presets_with_five_tasks': presets_with_five_tasks,
    })


@login_required
def task_list_view(request):
    """Полный список всех задач пользователя с учётом фильтра «только важные»."""
    only_important = _is_important_filter_active(request)
    tasks_qs = Task.objects.filter(user=request.user).select_related('priority', 'time_preset')
    if only_important:
        tasks_qs = tasks_qs.filter(is_important=True)

    return render(request, 'tasks/task_list.html', {
        'tasks': tasks_qs,
        'only_important': only_important,
    })


@login_required
def task_create_view(request):
    """Создание новой задачи с автоподбором пресета при ручном вводе времени."""
    if request.method == 'POST':
        form = TaskCreateForm(request.POST)
        if form.is_valid():
            task = form.save(commit=False)
            task.user = request.user
            task.duration_minutes = form.cleaned_data['computed_duration_minutes']
            task.save()
            preset_info = f" (привязан пресет: {task.time_preset.name})" if task.time_preset else ""
            messages.success(request, f'Задача «{task.title}» создана{preset_info}.')
            return redirect('tasks:task_detail', pk=task.pk)
    else:
        form = TaskCreateForm()

    return render(request, 'tasks/task_form.html', {
        'form': form,
        'only_important': _is_important_filter_active(request),
    })


@login_required
def task_detail_view(request, pk):
    """
    Просмотр конкретной задачи:
    - полное описание, приоритет, важность, время и дата создания;
    - возможность удалить задачу;
    - быстрое изменение времени выполнения (с автоподбором пресета);
    - кнопка перехода на страницу редактирования текста.
    """
    task = get_object_or_404(Task, pk=pk, user=request.user)

    if request.method == 'POST':
        # Обработка быстрого изменения времени выполнения прямо со страницы задачи
        duration_form = TaskDurationForm(request.POST)
        if duration_form.is_valid():
            task.duration_minutes = duration_form.cleaned_data['computed_duration_minutes']
            task.save()
            preset_info = f" -> пресет «{task.time_preset.name}»" if task.time_preset else ""
            messages.success(request, f'Время выполнения обновлено: {task.human_duration()}{preset_info}.')
            return redirect('tasks:task_detail', pk=task.pk)
    else:
        duration_form = TaskDurationForm(initial={'preset_choice': task.time_preset})

    return render(request, 'tasks/task_detail.html', {
        'task': task,
        'duration_form': duration_form,
        'only_important': _is_important_filter_active(request),
    })


@login_required
def task_edit_text_view(request, pk):
    """Отдельная страница редактирования текста, приоритета, важности и статуса задачи."""
    task = get_object_or_404(Task, pk=pk, user=request.user)
    if request.method == 'POST':
        form = TaskTextEditForm(request.POST, instance=task)
        if form.is_valid():
            form.save()
            messages.success(request, 'Изменения сохранены.')
            return redirect('tasks:task_detail', pk=task.pk)
    else:
        form = TaskTextEditForm(instance=task)

    return render(request, 'tasks/task_edit_text.html', {
        'task': task,
        'form': form,
        'only_important': _is_important_filter_active(request),
    })


@login_required
@require_POST
def task_delete_view(request, pk):
    """Удаление задачи текущего пользователя."""
    task = get_object_or_404(Task, pk=pk, user=request.user)
    title = task.title
    task.delete()
    messages.info(request, f'Задача «{title}» удалена.')
    return redirect('tasks:home')


@login_required
@require_POST
def task_toggle_done_view(request, pk):
    """Быстрое переключение статуса «готово / не готово»."""
    task = get_object_or_404(Task, pk=pk, user=request.user)
    task.is_done = not task.is_done
    task.save(update_fields=['is_done'])
    return redirect('tasks:task_detail', pk=task.pk)


@login_required
def preset_full_list_view(request, preset_id):
    """Полный список задач для выбранного временного пресета."""
    preset = get_object_or_404(TimePreset, pk=preset_id)
    only_important = _is_important_filter_active(request)

    tasks_qs = Task.objects.filter(
        user=request.user,
        time_preset=preset
    ).select_related('priority')
    if only_important:
        tasks_qs = tasks_qs.filter(is_important=True)

    return render(request, 'tasks/preset_tasks.html', {
        'preset': preset,
        'tasks': tasks_qs,
        'only_important': only_important,
    })


@login_required
def preset_two_random_view(request, preset_id):
    """Выдача 2 случайных незавершённых задач на выбранный временной промежуток."""
    preset = get_object_or_404(TimePreset, pk=preset_id)
    only_important = _is_important_filter_active(request)

    tasks_qs = Task.objects.filter(
        user=request.user,
        time_preset=preset,
        is_done=False
    ).select_related('priority')
    if only_important:
        tasks_qs = tasks_qs.filter(is_important=True)

    random_tasks = list(tasks_qs.order_by('?')[:2])

    return render(request, 'tasks/random_tasks.html', {
        'preset': preset,
        'tasks': random_tasks,
        'mode_title': f'2 случайные задачи: {preset.name}',
        'count_requested': 2,
        'only_important': only_important,
    })


@login_required
def preset_one_random_view(request, preset_id):
    """
    Раздел «Одна рандомная задача по времени»:
    выдаёт 1 случайную задачу соответствующей продолжительности независимо от сложности/приоритета.
    """
    preset = get_object_or_404(TimePreset, pk=preset_id)
    only_important = _is_important_filter_active(request)

    tasks_qs = Task.objects.filter(
        user=request.user,
        time_preset=preset,
        is_done=False
    ).select_related('priority')
    if only_important:
        tasks_qs = tasks_qs.filter(is_important=True)

    random_tasks = list(tasks_qs.order_by('?')[:1])

    return render(request, 'tasks/random_tasks.html', {
        'preset': preset,
        'tasks': random_tasks,
        'mode_title': f'Одна рандомная задача: {preset.name}',
        'count_requested': 1,
        'only_important': only_important,
    })
