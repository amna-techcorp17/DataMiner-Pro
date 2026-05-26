from __future__ import annotations

import random
import re
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from .config import config


PRICE_PATTERN = re.compile(r"(?P<currency>[$£€₹]|USD|GBP|EUR|INR)?\s*(?P<amount>\d[\d,]*(?:\.\d{1,2})?)")
RATING_PATTERN = re.compile(r"(?P<rating>\d(?:\.\d)?)\s*(?:/|out of)?\s*5", re.I)

RATING_WORDS = {
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
}


def absolute_url(base_url: str, href: str | None) -> str:
    if not href:
        return ""
    return urljoin(base_url, href.strip())


def build_page_url(url: str, page_number: int) -> str:
    if page_number <= 1:
        return url

    parsed = urlparse(url)
    path = parsed.path

    if "books.toscrape.com" in parsed.netloc:
        if path.endswith("index.html"):
            path = path.replace("index.html", f"page-{page_number}.html")
        elif "page-" in path:
            path = re.sub(r"page-\d+\.html", f"page-{page_number}.html", path)
        elif path.endswith("/"):
            path = f"{path}page-{page_number}.html"
        else:
            path = f"{path.rstrip('/')}/page-{page_number}.html"
        return urlunparse(parsed._replace(path=path))

    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    page_keys = ("page", "p", "pg")
    existing_key = next((key for key in page_keys if key in query), "page")
    query[existing_key] = str(page_number)
    return urlunparse(parsed._replace(query=urlencode(query)))


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def extract_price(value: str | None) -> float | None:
    if not value:
        return None
    match = PRICE_PATTERN.search(value.replace("\xa0", " "))
    if not match:
        return None
    amount = match.group("amount").replace(",", "")
    try:
        return float(Decimal(amount))
    except (InvalidOperation, ValueError):
        return None


def extract_rating(value: str | None) -> float | None:
    if not value:
        return None
    lowered = value.lower()
    for word, rating in RATING_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            return rating
    match = RATING_PATTERN.search(value)
    if match:
        return float(match.group("rating"))
    return None


def infer_category(title: str, source_category: str = "") -> str:
    text = f"{title} {source_category}".lower()
    category_keywords = {
        "Electronics": ("phone", "laptop", "headphone", "camera", "charger", "watch", "speaker"),
        "Fashion": ("shoe", "shirt", "dress", "jacket", "bag", "jean", "sneaker"),
        "Home": ("sofa", "chair", "lamp", "kitchen", "table", "mattress", "decor"),
        "Beauty": ("cream", "makeup", "serum", "perfume", "skin", "hair"),
        "Books": ("book", "novel", "paperback", "hardcover", "story"),
        "Real Estate": ("apartment", "house", "bedroom", "bathroom", "sqft", "property"),
    }
    for category, keywords in category_keywords.items():
        if any(keyword in text for keyword in keywords):
            return category
    return source_category or "General"


def timestamped_filename(prefix: str, extension: str) -> str:
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "_", prefix).strip("_").lower() or "report"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{safe_prefix}_{stamp}.{extension.lstrip('.')}"


def polite_delay() -> None:
    time.sleep(random.uniform(config.min_delay_seconds, config.max_delay_seconds))


def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def first_non_empty(values: Iterable[str | None]) -> str:
    for value in values:
        cleaned = clean_text(value)
        if cleaned:
            return cleaned
    return ""
