# Todo — Система управления задачами на Django 5 + Telegram-бот

## Установка и запуск

1. Создайте базу данных в PostgreSQL (`psql`):
   ```sql
   CREATE DATABASE todo_db;
   CREATE USER todo_user WITH PASSWORD 'strong_password';
   GRANT ALL PRIVILEGES ON DATABASE todo_db TO todo_user;
   ```

2. Установите зависимости:
   ```bash
   pip install -r requirements.txt
   ```

3. Скопируйте `.env.example` в `.env` и заполните настройки БД и Telegram-бота:
   ```bash
   cp .env.example .env
   ```

4. Выполните миграции, загрузите пресеты/приоритеты/настройки бота и создайте суперпользователя:
   ```bash
   python manage.py makemigrations accounts tasks
   python manage.py migrate
   python manage.py seed_defaults
   python manage.py createsuperuser
   python manage.py collectstatic --noinput
   ```

5. Запустите Telegram-бота (polling):
   ```bash
   python manage.py runbot
   ```

6. Для продакшена используйте примеры в папке `deploy/` (Gunicorn + Nginx).
