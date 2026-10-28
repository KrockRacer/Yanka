# Янка 2.0

Новый проект белорусскоязычного ИИ-помощника. Реализация создаётся с нуля; код старой версии не переносится.

## Стек первого этапа

- Python 3.11+
- FastAPI и Uvicorn
- Pydantic Settings для конфигурации
- pytest для тестов
- Gemini и Mistral будут подключены через общий интерфейс провайдеров на следующих этапах.
- ElevenLabs будет отдельной интеграцией озвучки.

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

Запуск тестов:

```powershell
pytest
ruff check .
```

## Секреты

Реальные ключи хранятся только в локальном `.env` или в защищённом окружении сервера. `.env` исключён из Git. Никогда не вставляйте ключи в исходный код, README или frontend.

## Этапы разработки

1. Базовый backend и конфигурация.
2. Единый интерфейс провайдеров, Gemini и Mistral.
3. Потоковая генерация и управляемый fallback.
4. Web-интерфейс по макету Figma.
5. ElevenLabs TTS.
6. Защита публичного сервиса и развёртывание.
