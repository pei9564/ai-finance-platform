"""Manage reading categories and move individual events."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from finance_scraper.storage import reading_categories as categories
from finance_scraper.storage.tracking import CatalogConflict

router = APIRouter(prefix="/api/reading-categories", tags=["閱讀分類"])
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class CategoryName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class NewCategory(CategoryName):
    parent_id: str | None = Field(default=None, max_length=64)


class EventCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category_id: str | None = Field(max_length=64)


@router.get("")
async def list_categories():
    return {"categories": await categories.list_categories()}


@router.post("", status_code=201)
async def add_category(body: NewCategory):
    try:
        return await categories.save_category(body.name, parent_id=body.parent_id)
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc


@router.patch("/{category_id}")
async def rename_category(category_id: str, body: CategoryName):
    try:
        result = await categories.save_category(body.name, category_id=category_id)
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    if result is None:
        raise HTTPException(404, "找不到閱讀分類。")
    return result


@router.delete("/{category_id}")
async def delete_category(category_id: str):
    if not await categories.delete_category(category_id):
        raise HTTPException(404, "找不到閱讀分類。")
    return {"deleted": category_id}


@router.put("/events/{uid}")
async def move_event(uid: str, body: EventCategory):
    try:
        found = await categories.assign_event(uid, body.category_id)
    except CatalogConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    if not found:
        raise HTTPException(404, "找不到文章。")
    return {"category_id": body.category_id}
