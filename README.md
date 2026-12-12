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
Authentication. Для чата и удаления настройте на сервере Application
Default Credentials. Подходит назначенная сервисная учётная запись или
`GOOGLE_APPLICATION_CREDENTIALS` с путём к файлу за пределами репозитория.
Сервер сверяет токен с Firebase Auth, проверяет отзыв и читает маркер
удаления в Firestore. Без этих прав доступ к модели будет закрыт.
Не передавайте сервисные учётные данные фронтенду.

Запустите фронтенд во втором терминале через `npm ci` и `npm run dev` в
каталоге `frontend`. Для сборки нужен Node.js 24.12 или новее. Используйте
`frontend/.env.example` как шаблон публичной конфигурации Firebase.

### Перед обновлением

Сначала сверьте проект и базу по [инструкции развёртывания](docs/DEPLOYMENT.md).
Обе переменные ID базы в шаблонах пустые, что выбирает стандартную `(default)`.
Именованная база `default` является отдельной. Приложение не переносит
существующие данные между базами. Если раньше использовались обе, до
включения удаления нужно сверить документы и подколлекции в каждой.

В каталоге `frontend` выполните `npm run check:firebase` перед сборкой.
Фронтенд при запуске с Firebase сверяет цель с `GET /api/v1/config`.
При несовпадении или недоступности API приложение предложит повторить проверку.
Гостевая история по умолчанию хранится в памяти страницы. Настройки чата
позволяют сохранить её в рамках вкладки, очистить или выбрать чаты для
переноса. Старый общий архив браузера открывается только по явной команде.

## Лимиты и защита чата

- Гость получает `GUEST_MESSAGE_LIMIT` сообщений за всё время (по умолчанию 7);
  счётчик не сбрасывается по дням. После лимита сервер отвечает `guest_limit`
  с HTTP 403, а интерфейс предлагает регистрацию.
- Минутные лимиты задаются `GUEST_RATE_PER_MINUTE` (3), `USER_RATE_PER_MINUTE`
  (10), `GUEST_IP_RATE_PER_MINUTE` (10) и `USER_IP_RATE_PER_MINUTE` (30).
- Дневные лимиты: `USER_DAILY_LIMIT` (150), `GUEST_IP_DAILY_LIMIT` (30) и общий
  `GLOBAL_DAILY_LIMIT` (1500) на реальные вызовы Gemini, включая повторы и
  запасную модель. День считается по `DAILY_RESET_TZ`; на Windows без tzdata
  `Europe/Minsk` откатывается на UTC с предупреждением в логе.
- Счётчики хранятся в SQLite `GUEST_DB_PATH` (WAL, busy timeout). IP пишется
  только как HMAC-SHA256 с `RATE_LIMIT_SALT`; IPv6 группируется по /64, а
  IPv4-mapped адреса считаются как IPv4. Соль обязательна, без неё backend не
  стартует. Не коммитьте БД: `data/` исключён из Git.
- `CHAT_KILL_SWITCH=true` останавливает чат. `KILL_SWITCH_FILE` задаёт файл-флаг,
  который проверяется на каждом запросе; пустое значение отключает флаг.
- Лимит резервируется после проверки тела запроса и до вызова модели.
  Сообщение возвращается только при ошибке сервера
  или провайдера до первого токена. Отмена клиентом и ошибка после первого
  токена сообщение не возвращают; счётчик вызовов Gemini не возвращается никогда.
- Старые записи чистятся автоматически: дневные через 35 дней, глобальные через
  400, гостевые через 180 дней без активности.
- Для SSE ошибки лимитов приходят событием `error` с `code`, `retry_after` и
  `limit` (для `guest_limit`); для JSON — тем же объектом с HTTP 403/429/503 и
  заголовком `Retry-After`, если он есть.

Для диагностики и ручной очистки есть `scripts/limits_admin.py`. Он читает
`GUEST_DB_PATH`, `RATE_LIMIT_SALT` и `DAILY_RESET_TZ` из окружения и печатает
только агрегаты и первые 8 символов HMAC-хешей:

```bash
python scripts/limits_admin.py status
python scripts/limits_admin.py guest <full-uid>
python scripts/limits_admin.py reset-guest <full-uid>
python scripts/limits_admin.py ip <text-address>
python scripts/limits_admin.py cleanup
```

`status`, `guest` и `ip` открывают базу только для чтения; `reset-guest` и
`cleanup` — единственные команды, которые пишут.

Минутные счётчики живут в памяти каждого процесса, дневные и гостевые — в SQLite.
Для нескольких машин или защиты от сетевого DDoS нужны общий лимитер и
ограничения на reverse proxy/уровне хостинга. Если backend стоит за Nginx,
привяжите Uvicorn только к loopback, включите
`--proxy-headers --forwarded-allow-ips=127.0.0.1`, а в Nginx перезаписывайте
`X-Forwarded-For` значением `$remote_addr`, чтобы клиент не мог подставить
свой адрес.

Для production укажите точные origin-адреса фронтенда в
`CORS_ALLOWED_ORIGINS` (через запятую). Не используйте `*`. Настройте
отдельный HTTPS-маршрут `/api` до FastAPI: SPA fallback в `firebase.json`
сам по себе backend не проксирует.

Удаление аккаунта выполняется через `DELETE /api/v1/account` после повторного
входа. Перед включением этой функции примените `firestore.rules` к той же базе,
с которой работает API. Закрытая коллекция `accountDeletions` блокирует доступ
к данным во время удаления и хранит маркер завершения для безопасного повтора.
Для серверной операции Firebase Admin нужны права на удаление пользователей
Auth и доступ к документам Firestore. Для именованной базы укажите
`FIRESTORE_DATABASE_ID` на сервере и тот же ID в настройке фронтенда.
Для удаления нужен заголовок `X-Yanka-Database` с фактическим ID базы,
включая скобки в `(default)`. Старые клиенты без заголовка получают HTTP 409.
Новый клиент добавляет заголовок сам. Этапы операции и сроки хранения
описаны в [документации по безопасности](docs/SECURITY.md).

Запуск тестов:

```powershell
pytest
ruff check .
```

Интеграционный тест Firebase запускается только с проектом-эмулятором
`demo-yanka`. Запустите Auth и Firestore через
`firebase emulators:start --only auth,firestore --project demo-yanka`.
Для отдельного тестового экземпляра FastAPI на порту 18000 задайте
`FIREBASE_PROJECT_ID=demo-yanka`, `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099`,
`FIRESTORE_EMULATOR_HOST=127.0.0.1:8080`, тестовые `RATE_LIMIT_SALT`,
`GUEST_DB_PATH` и `GEMINI_MODEL`. Запустите временный API с тестовой моделью
командой `uvicorn emulator_app:app --app-dir backend/tests --host 127.0.0.1 --port 18000`
из отдельного рабочего каталога без production `.env`.
В каталоге `frontend` выполните
`npm run test:firebase`. Экземпляр API с эмуляторами должен слушать только
локальный интерфейс.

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

## Справочные материалы

Чтобы включить поиск по Беларускай Вікіпедыі, установите
`KNOWLEDGE_ENABLED=true` в серверном `.env`. Запустите FastAPI и Vite
по инструкции выше и спросите «Хто такі Францыск Скарына?». Параметры бюджета,
кэша и User-Agent приведены в `.env.example`. Поиск включается только для
подходящих справочных вопросов. Он может отправлять короткую тему в Wikimedia.

- [Архитектура и контракт API](docs/architecture.md)
- [Источники и лицензии](docs/KNOWLEDGE_SOURCES.md)
- [Развёртывание](docs/DEPLOYMENT.md)
- [Безопасность](docs/SECURITY.md)
- [Этапы и контрольные вопросы](docs/ROADMAP.md)
- [Yanka Language 1.0: правила, импорт и откат](docs/LANGUAGE.md)

## Этапы разработки

1. Базовый backend и конфигурация.
2. Интеграция Gemini с быстрой запасной моделью.
3. Потоковая генерация и управляемый fallback.
4. Web-интерфейс по макету Figma.
5. Защита публичного сервиса и развёртывание.
