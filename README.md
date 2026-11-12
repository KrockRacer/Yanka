# Янка 2.0

Новый проект белорусскоязычного ИИ-помощника. Реализация создаётся с нуля; код старой версии не переносится.

## Технологии

- Python 3.11+
- FastAPI и Uvicorn
- Pydantic Settings для конфигурации
- React, TypeScript, Vite и Firebase Authentication/Firestore
- Gemini с основной и запасной моделью

## Локальный запуск на Windows

Откройте PowerShell в корне проекта и выполните:

```powershell
py --version
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env
uvicorn app.main:app --reload --app-dir backend
```

Откройте:
- http://127.0.0.1:8000/
- http://127.0.0.1:8000/api/v1/health
- http://127.0.0.1:8000/docs

Для работы чата задайте одинаковый Firebase project ID в корневом `.env`
(`FIREBASE_PROJECT_ID`) и `frontend/.env.local`
(`VITE_FIREBASE_PROJECT_ID`). В Firebase Console включите Anonymous
Authentication. Backend проверяет Firebase ID token; для Firebase Admin SDK
настройте Application Default Credentials через переменную окружения
`GOOGLE_APPLICATION_CREDENTIALS`, указывающую на файл service account вне Git.
Не помещайте этот файл или его содержимое в репозиторий.

Чат ограничен 10 запросами в минуту на пользователя и IP в каждом экземпляре
backend. Для нескольких процессов/серверов и защиты от сетевого DDoS нужны
общий rate limiter и ограничения на reverse proxy/уровне хостинга. Если
backend стоит за Nginx, привяжите Uvicorn только к loopback, включите
`--proxy-headers --forwarded-allow-ips=127.0.0.1`, а в Nginx перезаписывайте
`X-Forwarded-For` значением `$remote_addr`.

Для production укажите точные origin-адреса фронтенда в
`CORS_ALLOWED_ORIGINS` (через запятую). Не используйте `*`. Настройте
отдельный HTTPS-маршрут `/api` до FastAPI: SPA fallback в `firebase.json`
сам по себе backend не проксирует.

Запуск тестов:

```powershell
pytest
ruff check .
```

## LLM: модели и поведение

Модели задаются только в `.env`: `GEMINI_MODEL` — основная, необязательная
`GEMINI_FALLBACK_MODEL` — запасная (пусто — работа с одной моделью). Уровень
размышления — `GEMINI_THINKING_LEVEL` (`low`, `medium`, `high`). Не используйте
алиасы `*-latest`: провайдер может сменить их без предупреждения.

При ошибке основной модели backend один раз повторяет запрос и затем сразу
переходит на запасную при 503, 429, 404 (модель не найдена), сетевой ошибке или
если первый токен не пришёл за `LLM_FIRST_TOKEN_BUDGET_SECONDS`. Ошибки
400/403 не повторяются. Если обе модели вернули 404, клиент получает
`model_unavailable`.
После `LLM_BREAKER_THRESHOLD` отказов основной модели за
`LLM_BREAKER_WINDOW_SECONDS` запросы на это окно идут сразу на запасную.
Общий потолок ответа — `LLM_TIMEOUT_SECONDS`, иначе ответ прерывается кодом
`llm_timeout`.

Проверка модели без запуска сервера (один короткий запрос):

```powershell
python scripts/check_model.py
python scripts/check_model.py gemini-3.6-flash
```

Коды ошибок API и SSE: `model_unavailable`, `quota_exceeded`,
`llm_unavailable`, `provider_auth_error`, `llm_timeout`.

## Секреты

Реальные ключи хранятся только в локальном `.env` или в защищённом окружении сервера. `.env` исключён из Git. Никогда не вставляйте ключи в исходный код, README или frontend.

## Этапы разработки

1. Базовый backend и конфигурация.
2. Интеграция Gemini с быстрой запасной моделью.
3. Потоковая генерация и управляемый fallback.
4. Web-интерфейс по макету Figma.
5. Защита публичного сервиса и развёртывание.
