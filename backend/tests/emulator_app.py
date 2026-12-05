"""Loopback-only API fixture for the demo-yanka Firebase emulator suite."""

import asyncio
import os

import firebase_admin
from app.api.routes import chat
from app.main import app  # noqa: F401 - Uvicorn entry point
from firebase_admin.credentials import Base
from google.auth.credentials import AnonymousCredentials

if (
    os.environ.get("FIREBASE_PROJECT_ID") != "demo-yanka"
    or os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") != "127.0.0.1:9099"
    or os.environ.get("FIRESTORE_EMULATOR_HOST") != "127.0.0.1:8080"
):
    raise RuntimeError("The test API requires the loopback Firebase emulators")


class EmulatorCredentials(Base):
    def get_credential(self):
        return AnonymousCredentials()


class FixtureModel:
    async def stream(self, _message, _history, *, response_language="be"):
        yield "Test "
        await asyncio.sleep(0.1)
        yield "answer"


firebase_admin.initialize_app(EmulatorCredentials(), {"projectId": "demo-yanka"})
chat.build_llm = FixtureModel
