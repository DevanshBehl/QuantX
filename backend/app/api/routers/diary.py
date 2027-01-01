"""GET /diary: forecasts saved before the outcome was known, and how they turned out."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas.common import Meta
from app.api.schemas.diary import DiaryOut, DiarySummary
from app.core.config import get_settings
from app.diary.run import SUMMARY

router = APIRouter(tags=["diary"])


@router.get("/diary", response_model=DiaryOut)
def get_diary() -> DiaryOut:
    """The diary as its last daily run left it. Read only: the run itself is `scripts/diary.py`."""
    try:
        text = (get_settings().quantx_diary_dir / SUMMARY).read_text()
    except FileNotFoundError:
        found = DiarySummary()
    else:
        found = DiarySummary.model_validate_json(text)
    newest = max((f.as_of for f in found.latest), default=None)
    return DiaryOut(
        **found.model_dump(), meta=Meta(data_as_of=newest, data_nature="model_estimate")
    )
