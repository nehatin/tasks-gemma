"""
Представления (views) для регистрации, входа/выхода, профиля
и двух способов авторизации через Telegram (Login Widget + бот polling).
"""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from .forms import BootstrapAuthenticationForm, UserRegisterForm
from .models import TelegramAuthToken, TelegramProfile
from .telegram_auth import get_or_create_user_by_telegram, verify_telegram_widget_data


class CustomLoginView(LoginView):
    """Страница входа: обычная форма + виджет Telegram + одноразовый код для бота."""
    template_name = 'accounts/login.html'
    authentication_form = BootstrapAuthenticationForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Создаём токен для входа через Telegram-бота (deep-link / код)
        auth_token = TelegramAuthToken.objects.create()
        context['tg_token'] = auth_token
        context['telegram_bot_username'] = settings.TELEGRAM_BOT_USERNAME
        return context


class CustomLogoutView(LogoutView):
    """Выход из аккаунта."""
    pass


def register_view(request):
    """Регистрация нового пользователя на сайте."""
    if request.user.is_authenticated:
        return redirect('tasks:home')

    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Аккаунт успешно создан! Добро пожаловать.')
            return redirect('tasks:home')
    else:
        form = UserRegisterForm()

    return render(request, 'accounts/register.html', {'form': form})


def telegram_widget_callback(request):
    """
    Обработчик обратного вызова от Telegram Login Widget (работает на домене с HTTPS).
    """
    data = {
        'id': request.GET.get('id'),
        'first_name': request.GET.get('first_name', ''),
        'last_name': request.GET.get('last_name', ''),
        'username': request.GET.get('username', ''),
        'photo_url': request.GET.get('photo_url', ''),
        'auth_date': request.GET.get('auth_date'),
        'hash': request.GET.get('hash'),
    }

    if not verify_telegram_widget_data(data):
        messages.error(request, 'Не удалось проверить подпись Telegram. Попробуйте войти через бота.')
        return redirect('accounts:login')

    tg_id = int(data['id'])
    # Если пользователь уже вошёл на сайте — привязываем Telegram к текущему аккаунту
    if request.user.is_authenticated:
        existing = TelegramProfile.objects.filter(telegram_id=tg_id).first()
        if existing and existing.user != request.user:
            messages.error(request, 'Этот Telegram-аккаунт уже привязан к другому пользователю.')
            return redirect('accounts:profile')
        TelegramProfile.objects.update_or_create(
            user=request.user,
            defaults={
                'telegram_id': tg_id,
                'telegram_username': data.get('username', ''),
                'first_name': data.get('first_name', ''),
            }
        )
        messages.success(request, 'Telegram успешно привязан к вашему профилю!')
        return redirect('accounts:profile')

    # Иначе входим или регистрируем нового пользователя
    user = get_or_create_user_by_telegram(
        telegram_id=tg_id,
        username=data.get('username', ''),
        first_name=data.get('first_name', '')
    )
    login(request, user)
    messages.success(request, 'Вы успешно вошли через Telegram!')
    return redirect('tasks:home')


def telegram_bot_check_token(request, token):
    """
    JSON-эндпоинт для проверки статуса токена (опрашивается страницей входа/профиля).
    Когда бот подтвердил токен, выполняет login() или привязку аккаунта.
    """
    auth_token = get_object_or_404(TelegramAuthToken, token=token)

    if auth_token.is_expired():
        return JsonResponse({'status': 'expired'})

    if not auth_token.is_confirmed or not auth_token.telegram_id:
        return JsonResponse({'status': 'pending'})

    if auth_token.is_used:
        return JsonResponse({'status': 'used'})

    # Если токен создавался для привязки к текущему пользователю
    if auth_token.user_to_link and request.user.is_authenticated:
        existing = TelegramProfile.objects.filter(telegram_id=auth_token.telegram_id).first()
        if existing and existing.user != request.user:
            return JsonResponse({'status': 'error', 'message': 'Telegram уже привязан к другому аккаунту.'})
        TelegramProfile.objects.update_or_create(
            user=request.user,
            defaults={
                'telegram_id': auth_token.telegram_id,
                'telegram_username': auth_token.telegram_username,
                'first_name': auth_token.telegram_first_name,
            }
        )
        auth_token.is_used = True
        auth_token.save(update_fields=['is_used'])
        return JsonResponse({'status': 'confirmed', 'redirect_url': '/accounts/profile/'})

    # Вход или автоматическая регистрация
    user = get_or_create_user_by_telegram(
        telegram_id=auth_token.telegram_id,
        username=auth_token.telegram_username,
        first_name=auth_token.telegram_first_name
    )
    auth_token.is_used = True
    auth_token.save(update_fields=['is_used'])
    login(request, user)
    return JsonResponse({'status': 'confirmed', 'redirect_url': '/'})


@login_required
def profile_view(request):
    """Страница профиля пользователя с возможностью привязать Telegram."""
    tg_profile = getattr(request.user, 'telegram_profile', None)
    link_token = None
    if not tg_profile:
        link_token = TelegramAuthToken.objects.create(user_to_link=request.user)

    return render(request, 'accounts/profile.html', {
        'tg_profile': tg_profile,
        'link_token': link_token,
        'telegram_bot_username': settings.TELEGRAM_BOT_USERNAME,
    })
