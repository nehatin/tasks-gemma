"""URL-маршруты приложения accounts."""
from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', views.CustomLogoutView.as_view(), name='logout'),
    path('register/', views.register_view, name='register'),
    path('profile/', views.profile_view, name='profile'),
    path('telegram/callback/', views.telegram_widget_callback, name='telegram_callback'),
    path('telegram/check/<uuid:token>/', views.telegram_bot_check_token, name='telegram_check_token'),
]
