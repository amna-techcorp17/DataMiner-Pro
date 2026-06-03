from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Iterable

from bs4 import BeautifulSoup, Tag

from .logger import get_logger
from .utils import absolute_url, clean_text, extract_price, extract_rating, first_non_empty, infer_category

logger = get_logger(__name__)


@dataclass(frozen=True)
class ParserOptions:
    card_selector: str = ""
    title_selector: str = ""
    price_selector: str = ""
    rating_selector: str = ""
    link_selector: str = ""


def parse_products(soup: BeautifulSoup, base_url: str, options: ParserOptions | None = None) -> list[dict]:
    options = options or ParserOptions()
    records = parse_json_ld_products(soup, base_url)
    html_records = parse_html_products(soup, base_url, options)
    records.extend(html_records)

    deduped: dict[tuple[str, str], dict] = {}
    for record in records:
        key = (record.get("title", "").lower(), record.get("url", ""))
        if key not in deduped and (record.get("title") or record.get("price") is not None):
            deduped[key] = record
    logger.info("Parsed %s products from %s", len(deduped), base_url)
    return list(deduped.values())


def parse_json_ld_products(soup: BeautifulSoup, base_url: str) -> list[dict]:
    records: list[dict] = []
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text(strip=True)
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for item in _flatten_json_ld(payload):
            if str(item.get("@type", "")).lower() != "product":
                continue
            offers = item.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            aggregate_rating = item.get("aggregateRating") or {}
            records.append(
                {
                    "title": clean_text(item.get("name")),
                    "price": extract_price(str(offers.get("price", ""))),
                    "rating": extract_rating(str(aggregate_rating.get("ratingValue", ""))),
                    "url": absolute_url(base_url, item.get("url") or offers.get("url")),
                    "image": _image_from_json_ld(item.get("image")),
                    "availability": clean_text(str(offers.get("availability", ""))).split("/")[-1],
                    "brand": _brand_from_json_ld(item.get("brand")),
                    "category": infer_category(clean_text(item.get("name")), clean_text(item.get("category"))),
                    "source_url": base_url,
                }
            )
    return records


def parse_html_products(soup: BeautifulSoup, base_url: str, options: ParserOptions) -> list[dict]:
    cards = _find_cards(soup, options.card_selector)
    records: list[dict] = []
    for card in cards:
        record = _parse_card(card, base_url, options)
        if _looks_like_product(record):
            records.append(record)
    return records


def _find_cards(soup: BeautifulSoup, selector: str = "") -> list[Tag]:
    if selector:
        return [tag for tag in soup.select(selector) if isinstance(tag, Tag)]

    selectors = [
        "[data-component-type='s-search-result']",
        "[data-asin][data-index]",
        ".s-result-item",
        "article.product_pod",
        "[itemtype*='Product']",
        "[data-testid*='product']",
        "[class*='product']",
        "[class*='listing']",
        "[class*='card']",
        "li",
    ]
    seen: set[int] = set()
    cards: list[Tag] = []
    for css in selectors:
        for tag in soup.select(css):
            if not isinstance(tag, Tag):
                continue
            identity = id(tag)
            text = clean_text(tag.get_text(" ", strip=True))
            if identity in seen or len(text) < 8:
                continue
            if extract_price(text) is None and css == "li":
                continue
            seen.add(identity)
            cards.append(tag)
    return cards


def _parse_card(card: Tag, base_url: str, options: ParserOptions) -> dict:
    title = _extract_title(card, options.title_selector)
    price_text = _extract_text(
        card,
        options.price_selector,
        [
            ".a-price .a-offscreen",
            ".a-price-whole",
            ".price_color",
            "[class*='price']",
            "[data-testid*='price']",
        ],
    )
    rating_text = _extract_text(
        card,
        options.rating_selector,
        [
            ".a-icon-alt",
            "span[aria-label*='stars' i]",
            ".star-rating",
            "[class*='rating']",
            "[aria-label*='rating' i]",
        ],
    )
    link = _extract_link(card, base_url, options.link_selector)
    image = _extract_image(card, base_url)
    text = clean_text(card.get_text(" ", strip=True))

    availability = first_non_empty(
        [
            _extract_text(card, "", [".availability", "[class*='stock']", "[class*='availability']"]),
            "In stock" if "in stock" in text.lower() else "",
            "Out of stock" if "out of stock" in text.lower() else "",
        ]
    )
    brand = _extract_text(card, "", ["[class*='brand']", "[data-brand]"])
    category = _extract_text(card, "", ["[class*='category']", "[data-category]"])

    return {
        "title": title,
        "price": extract_price(price_text or text),
        "rating": _rating_from_card(card, rating_text or text),
        "url": link,
        "image": image,
        "availability": availability,
        "brand": brand,
        "category": infer_category(title, category),
        "source_url": base_url,
    }


def _extract_title(card: Tag, selector: str = "") -> str:
    if selector:
        selected = card.select_one(selector)
        if selected:
            return clean_text(selected.get("title") or selected.get_text(" ", strip=True))

    title_sources = [
        lambda: card.select_one("h2 a span"),
        lambda: card.select_one("h2 span"),
        lambda: card.select_one(".a-size-medium.a-color-base.a-text-normal"),
        lambda: card.select_one(".a-size-base-plus.a-color-base.a-text-normal"),
        lambda: card.select_one("[data-cy='title-recipe'] span"),
        lambda: card.select_one("h1"),
        lambda: card.select_one("h2"),
        lambda: card.select_one("h3"),
        lambda: card.select_one("[class*='title']"),
        lambda: card.select_one("[class*='name']"),
        lambda: card.select_one("a[title]"),
        lambda: card.select_one("img[alt]"),
    ]
    for source in title_sources:
        tag = source()
        if tag:
            return clean_text(tag.get("title") or tag.get("alt") or tag.get_text(" ", strip=True))
    return ""


def _extract_text(card: Tag, selector: str, fallback_selectors: Iterable[str]) -> str:
    selectors = [selector] if selector else []
    selectors.extend(fallback_selectors)
    for css in selectors:
        if not css:
            continue
        tag = card.select_one(css)
        if tag:
            attr_text = tag.get("aria-label") or tag.get("data-rating") or tag.get("data-brand") or tag.get("data-category")
            return clean_text(attr_text or tag.get_text(" ", strip=True) or " ".join(tag.get("class", [])))
    return ""


def _extract_link(card: Tag, base_url: str, selector: str = "") -> str:
    link_tag = card.select_one(selector) if selector else None
    if not link_tag:
        link_tag = card.select_one("h2 a[href], a.a-link-normal.s-no-outline[href], a[href*='/dp/']")
    if not link_tag:
        link_tag = card.select_one("a[href]")
    if not link_tag:
        return ""
    return absolute_url(base_url, link_tag.get("href"))


def _extract_image(card: Tag, base_url: str) -> str:
    image = card.select_one("img[src], img[data-src]")
    if not image:
        return ""
    return absolute_url(base_url, image.get("src") or image.get("data-src"))


def _rating_from_card(card: Tag, text: str) -> float | None:
    classes = " ".join(card.get("class", []))
    for rating_source in (text, classes):
        rating = extract_rating(rating_source)
        if rating is not None:
            return rating
    rating_tag = card.select_one(".star-rating")
    if rating_tag:
        return extract_rating(" ".join(rating_tag.get("class", [])))
    return None


def _looks_like_product(record: dict) -> bool:
    return bool(record.get("title")) and (record.get("price") is not None or bool(record.get("url")))


def _flatten_json_ld(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [item for part in payload for item in _flatten_json_ld(part)]
    if isinstance(payload, dict):
        graph = payload.get("@graph")
        if isinstance(graph, list):
            return [item for part in graph for item in _flatten_json_ld(part)]
        return [payload]
    return []


def _image_from_json_ld(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, dict):
        return str(value.get("url", ""))
    return ""


def _brand_from_json_ld(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return clean_text(value.get("name"))
    return ""
