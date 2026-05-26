from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .logger import get_logger
from .utils import clean_text, extract_price, extract_rating, infer_category

logger = get_logger(__name__)


REPORT_COLUMNS = [
    "title",
    "price",
    "rating",
    "category",
    "brand",
    "availability",
    "url",
    "image",
    "source_url",
]


@dataclass(frozen=True)
class CleanResult:
    dataframe: pd.DataFrame
    original_count: int
    cleaned_count: int
    duplicates_removed: int
    missing_removed: int


def clean_records(records: list[dict]) -> CleanResult:
    original_count = len(records)
    df = pd.DataFrame(records)

    if df.empty:
        return CleanResult(_empty_dataframe(), original_count, 0, 0, 0)

    for column in REPORT_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    before_missing = len(df)
    df["title"] = df["title"].map(clean_text)
    df = df[df["title"].astype(bool)]
    df = df.dropna(how="all")
    missing_removed = before_missing - len(df)

    for column in ("brand", "availability", "category", "url", "image", "source_url"):
        df[column] = df[column].fillna("").map(clean_text)

    df["price"] = df["price"].apply(lambda value: value if pd.notna(value) and value != "" else None)
    df["price"] = df["price"].apply(lambda value: value if isinstance(value, (int, float)) else extract_price(str(value)))
    df["rating"] = df["rating"].apply(lambda value: value if pd.notna(value) and value != "" else None)
    df["rating"] = df["rating"].apply(lambda value: value if isinstance(value, (int, float)) else extract_rating(str(value)))
    df["rating"] = df["rating"].apply(lambda value: value if value is None or 0 <= float(value) <= 5 else None)
    df["category"] = df.apply(lambda row: infer_category(row["title"], row.get("category", "")), axis=1)

    before_dupes = len(df)
    df = df.drop_duplicates(subset=["title", "url"], keep="first")
    duplicates_removed = before_dupes - len(df)

    df = df[REPORT_COLUMNS].sort_values(by=["category", "title"], kind="stable").reset_index(drop=True)
    logger.info(
        "Cleaned records: original=%s cleaned=%s duplicates_removed=%s missing_removed=%s",
        original_count,
        len(df),
        duplicates_removed,
        missing_removed,
    )
    return CleanResult(df, original_count, len(df), duplicates_removed, missing_removed)


def build_statistics(df: pd.DataFrame, duplicates_removed: int = 0) -> dict:
    if df.empty:
        return {
            "total_products": 0,
            "average_price": 0,
            "top_category": "N/A",
            "duplicates_removed": duplicates_removed,
            "average_rating": 0,
        }

    numeric_prices = pd.to_numeric(df["price"], errors="coerce")
    numeric_ratings = pd.to_numeric(df["rating"], errors="coerce")
    category_counts = df["category"].replace("", "General").value_counts()
    return {
        "total_products": int(len(df)),
        "average_price": round(float(numeric_prices.mean()), 2) if numeric_prices.notna().any() else 0,
        "top_category": str(category_counts.index[0]) if not category_counts.empty else "N/A",
        "duplicates_removed": int(duplicates_removed),
        "average_rating": round(float(numeric_ratings.mean()), 2) if numeric_ratings.notna().any() else 0,
    }


def _empty_dataframe() -> pd.DataFrame:
    return pd.DataFrame(columns=REPORT_COLUMNS)
