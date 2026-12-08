"""Главный маршрутизатор проекта todo."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Административная панель Django
    path('admin/', admin.site.urls),
    # Авторизация, регистрация и вход через Telegram
    path('accounts/', include('accounts.urls')),
    # Основной функционал управления задачами
    path('', include('tasks.urls')),
]
