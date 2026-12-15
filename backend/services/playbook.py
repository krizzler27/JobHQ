"""Read-only Playbook service loading developer-authored Markdown guides."""

import math
import re
import sys
from pathlib import Path
from typing import Any


def _resolve_playbook_content_dir() -> Path:
    """Resolve the Playbook Markdown directory for dev and PyInstaller builds."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "backend" / "content" / "playbook"
        if bundled.is_dir():
            return bundled
    return Path(__file__).resolve().parent.parent / "content" / "playbook"


def _estimate_read_minutes(content: str) -> int:
    words = len(re.findall(r"\S+", content or ""))
    return max(1, math.ceil(words / 180))


def _parse_frontmatter_markdown(raw_text: str, fallback_slug: str) -> dict[str, Any]:
    """Parse lightweight `---` frontmatter and Markdown body from a `.md` file."""
    text = raw_text.replace("\r\n", "\n")
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---\n"):
        end_idx = text.find("\n---\n", 4)
        if end_idx != -1:
            header_block = text[4:end_idx]
            body = text[end_idx + 5 :]
            for line in header_block.splitlines():
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                meta[key.strip().lower()] = value.strip()

    body = body.strip()
    slug = meta.get("slug") or fallback_slug
    title = meta.get("title") or slug.replace("-", " ").title()
    is_pinned = meta.get("is_pinned", "false").lower() in ("true", "1", "yes")
    try:
        sort_order = int(meta.get("sort_order", "100"))
    except ValueError:
        sort_order = 100

    return {
        "slug": slug,
        "title": title,
        "subtitle": meta.get("subtitle", ""),
        "category": meta.get("category", "Workflow") or "Workflow",
        "action_tab": meta.get("action_tab", ""),
        "action_label": meta.get("action_label", ""),
        "read_minutes": _estimate_read_minutes(body),
        "is_pinned": is_pinned,
        "sort_order": sort_order,
        "content": body,
    }


def load_default_playbook_articles(content_dir: Path | None = None) -> list[dict[str, Any]]:
    """Load Playbook articles directly from `.md` files in `backend/content/playbook/`."""
    directory = content_dir or _resolve_playbook_content_dir()
    if not directory.is_dir():
        return []
    articles: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.md")):
        fallback_slug = re.sub(r"^\d+-", "", path.stem)
        raw_text = path.read_text(encoding="utf-8")
        articles.append(_parse_frontmatter_markdown(raw_text, fallback_slug))
    articles.sort(key=lambda item: (not item["is_pinned"], item["sort_order"], item["slug"]))
    return articles


class PlaybookService:
    """Read-only service for serving official Playbook guides."""

    def __init__(self, content_dir: Path | None = None) -> None:
        self.content_dir = content_dir

    def list_articles(self, category: str = "", search: str = "") -> list[dict[str, Any]]:
        articles = load_default_playbook_articles(self.content_dir)
        cleaned_category = (category or "").strip()
        if cleaned_category and cleaned_category.lower() != "all":
            articles = [a for a in articles if a["category"] == cleaned_category]
        cleaned_search = (search or "").strip().lower()
        if cleaned_search:
            articles = [
                a
                for a in articles
                if cleaned_search in a["title"].lower()
                or cleaned_search in a["subtitle"].lower()
                or cleaned_search in a["content"].lower()
                or cleaned_search in a["category"].lower()
            ]
        return articles

    def get_article(self, slug: str) -> dict[str, Any] | None:
        target = (slug or "").strip()
        for article in load_default_playbook_articles(self.content_dir):
            if article["slug"] == target:
                return article
        return None
