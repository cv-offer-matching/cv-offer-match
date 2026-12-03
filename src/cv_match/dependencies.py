"""FastAPI dependency helpers."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from cv_match.container import AppContainer


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_db(request: Request) -> Iterator[Session]:
    db = get_container(request).db
    with db.session() as session:
        yield session


def get_settings(request: Request) -> Any:
    return get_container(request).settings
