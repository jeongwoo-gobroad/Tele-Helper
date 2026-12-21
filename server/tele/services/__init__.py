"""Synchronous service calls for the device controller's worker threads."""

import os
from collections.abc import Callable, Mapping

from . import assistant, gmail
from .common import ServiceError
from .voice import Voice

__all__ = ["Services", "ServiceError"]


class Services(Voice):
    def __init__(self, env: Mapping[str, str] | None = None):
        super().__init__(os.environ if env is None else env)

    def ask(self, mode: str, messages: list[dict], *,
            on_text: Callable[[str], None] | None = None, **options) -> dict:
        return assistant.ask(self.env, mode, messages, on_text=on_text, **options)

    def summary(self, mode: str, messages: list[dict]) -> dict:
        return assistant.summary(self.env, mode, messages)

    def review(self, messages: list[dict], *, language: str, level: str, situation: str, deep=False) -> dict:
        return assistant.review(self.env, messages, language=language, level=level,
                                situation=situation, deep=deep)

    def reserve(self, topic: str, slot: str) -> str:
        return gmail.reserve(self.env, topic, slot)
