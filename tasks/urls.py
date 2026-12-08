"""URL-маршруты приложения tasks."""
from django.urls import path
from . import views

app_name = 'tasks'

urlpatterns = [
    path('', views.home_view, name='home'),
    path('tasks/', views.task_list_view, name='task_list'),
    path('tasks/create/', views.task_create_view, name='task_create'),
    path('tasks/<int:pk>/', views.task_detail_view, name='task_detail'),
    path('tasks/<int:pk>/edit/', views.task_edit_text_view, name='task_edit_text'),
    path('tasks/<int:pk>/delete/', views.task_delete_view, name='task_delete'),
    path('tasks/<int:pk>/toggle-done/', views.task_toggle_done_view, name='task_toggle_done'),
    # Пресеты времени
    path('presets/<int:preset_id>/', views.preset_full_list_view, name='preset_full_list'),
    path('presets/<int:preset_id>/two-random/', views.preset_two_random_view, name='preset_two_random'),
    path('presets/<int:preset_id>/one-random/', views.preset_one_random_view, name='preset_one_random'),
]
