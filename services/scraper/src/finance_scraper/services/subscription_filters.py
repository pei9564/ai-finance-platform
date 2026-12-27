"""Literal, case-insensitive keyword matching shared by collection and previews."""

from __future__ import annotations


def filter_reason(event, include, exclude):
    include = [k.strip() for k in include if k.strip()]
    exclude = [k.strip() for k in exclude if k.strip()]
    text = (event.title + "\n" + (event.body or "")).casefold()
    for keyword in exclude:
        if keyword.casefold() in text:
            return "包含排除詞：「" + keyword + "」"
    if include and not any(keyword.casefold() in text for keyword in include):
        return "沒有包含任一指定關鍵字"
    return None
