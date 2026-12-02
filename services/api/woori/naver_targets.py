"""Public Naver destinations confirmed by the operator."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BlogTarget:
    blog_id: str
    default_category: str


TARGETS = {
    "politics": BlogTarget("krdd123", "정치"),
    "economy": BlogTarget("humor_log", "경제"),
    "general": BlogTarget("min6834", "이슈"),
}

GENERAL_CATEGORIES = {
    "IT": "AI·IT·테크",
    "자동차·모빌리티": "자동차·모빌리티",
    "사회 이슈": "이슈",
    "가전·생활제품": "가전·생활제품",
}


def select_target(kind: str, subtopic: str) -> tuple[str, str]:
    target = TARGETS[kind]
    category = GENERAL_CATEGORIES[subtopic] if kind == "general" else target.default_category
    return target.blog_id, category


def public_blog_url(blog_id: str | None) -> str | None:
    return f"https://blog.naver.com/{blog_id}" if blog_id else None
