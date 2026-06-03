from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

from src.cleaner import build_statistics, clean_records
from src.exporter import export_csv, export_excel
from src.logger import get_logger
from src.parser import ParserOptions
from src.scraper import WebScraper

logger = get_logger(__name__)


def run_pipeline(
    url: str,
    pages: int,
    mode: str,
    export_csv_file: bool = True,
    export_excel_file: bool = True,
    parser_options: ParserOptions | None = None,
    progress_callback=None,
) -> dict:
    started_at = time.perf_counter()
    scraper = WebScraper()
    scrape_result = scraper.scrape(
        url=url,
        pages=pages,
        mode=mode,  # type: ignore[arg-type]
        parser_options=parser_options,
        progress_callback=progress_callback,
    )
    if progress_callback:
        progress_callback("Cleaning data", 0.78)
    clean_result = clean_records(scrape_result.records)

    exports: dict[str, Path] = {}
    if export_csv_file:
        if progress_callback:
            progress_callback("Generating CSV report", 0.88)
        exports["csv"] = export_csv(clean_result.dataframe)
    if export_excel_file:
        if progress_callback:
            progress_callback("Generating Excel report", 0.96)
        exports["excel"] = export_excel(clean_result.dataframe, duplicates_removed=clean_result.duplicates_removed)

    if progress_callback:
        progress_callback("Done", 1.0)

    duration = round(time.perf_counter() - started_at, 2)
    success_rate = round((scrape_result.pages_scraped / max(pages, 1)) * 100, 1)

    return {
        "dataframe": clean_result.dataframe,
        "stats": build_statistics(clean_result.dataframe, clean_result.duplicates_removed),
        "exports": exports,
        "failed_urls": scrape_result.failed_urls,
        "diagnostics": scrape_result.diagnostics,
        "pages_scraped": scrape_result.pages_scraped,
        "requested_pages": pages,
        "duration": duration,
        "success_rate": success_rate,
        "original_count": clean_result.original_count,
        "missing_removed": clean_result.missing_removed,
    }


def render_dashboard() -> None:
    import plotly.express as px
    import streamlit as st

    st.set_page_config(page_title="DataMiner Pro", page_icon="DM", layout="wide")

    css_path = Path(__file__).parent / "assets" / "styles.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

    st.title("DataMiner Pro")
    st.caption("AI-style web scraping, data cleaning, analytics, and Excel report generation.")

    if "last_result" not in st.session_state:
        st.session_state.last_result = None
    if "scrape_history" not in st.session_state:
        st.session_state.scrape_history = []
    if "progress_events" not in st.session_state:
        st.session_state.progress_events = []

    with st.sidebar:
        st.header("Scrape Setup")
        url = st.text_input("Website URL", value="https://books.toscrape.com/")
        pages = st.number_input("Pages", min_value=1, max_value=50, value=1, step=1)
        mode = st.selectbox("Scraping Mode", ["auto", "static", "dynamic"], index=0)
        render_mode_badges()
        st.markdown(f"<div class='detect-card'>Detected Site Type<br><strong>{detect_site_type(url)}</strong></div>", unsafe_allow_html=True)
        export_csv_file = st.checkbox("Export CSV", value=True)
        export_excel_file = st.checkbox("Export Excel", value=True)

        with st.expander("Custom Selectors"):
            preset = st.selectbox(
                "Selector preset",
                ["Auto detect", "Amazon-style listing", "Books to Scrape", "Generic product cards"],
            )
            preset_values = selector_preset_values(preset)
            card_selector = st.text_input("Card selector", value=preset_values["card"], placeholder="article.product_pod")
            title_selector = st.text_input("Title selector", value=preset_values["title"], placeholder="h3 a")
            price_selector = st.text_input("Price selector", value=preset_values["price"], placeholder=".price_color")
            rating_selector = st.text_input("Rating selector", value=preset_values["rating"], placeholder=".star-rating")
            link_selector = st.text_input("Link selector", value=preset_values["link"], placeholder="h3 a")

        start = st.button("Start Scraping", type="primary", use_container_width=True)

    stats_placeholder = st.container()
    progress_bar = st.progress(0)
    status_placeholder = st.empty()
    terminal_placeholder = st.empty()
    result_placeholder = st.container()

    if start:
        st.session_state.progress_events = []
        parser_options = ParserOptions(
            card_selector=card_selector,
            title_selector=title_selector,
            price_selector=price_selector,
            rating_selector=rating_selector,
            link_selector=link_selector,
        )

        def update_progress(message: str, progress: float) -> None:
            st.session_state.progress_events.append(message)
            status_placeholder.markdown(f"<span class='status-pill'>{message}</span>", unsafe_allow_html=True)
            progress_bar.progress(progress)
            render_live_terminal(st.session_state.progress_events, terminal_placeholder)

        try:
            result = run_pipeline(
                url=url,
                pages=int(pages),
                mode=mode,
                export_csv_file=export_csv_file,
                export_excel_file=export_excel_file,
                parser_options=parser_options,
                progress_callback=update_progress,
            )
            result["url"] = url
            result["mode"] = mode
            result["site_type"] = detect_site_type(url)
            result["scraped_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            st.session_state.last_result = result
            add_history(result)
        except Exception as exc:  # noqa: BLE001 - dashboard should show friendly errors
            logger.exception("Dashboard scrape failed: %s", exc)
            st.error(f"Scraping failed: {exc}")

    if st.session_state.last_result:
        progress_bar.progress(1.0)
        status_placeholder.markdown("<span class='status-pill'>Done</span>", unsafe_allow_html=True)
        render_live_terminal(st.session_state.progress_events or ["Loaded previous scrape"], terminal_placeholder)
        result = st.session_state.last_result
        df: pd.DataFrame = result["dataframe"]
        stats = result["stats"]
        insights = generate_insights(df, stats, result)
        summary = build_ai_summary(df, stats, result, insights)

        with stats_placeholder:
            render_metrics(stats, result)

        with result_placeholder:
            if result["failed_urls"]:
                st.warning(f"Failed URLs: {', '.join(result['failed_urls'])}")
            if df.empty:
                render_no_data_guidance(result)
                render_history()
            else:
                render_success_panel(result)
                render_insights(summary, insights)
                render_categorization_panel(df)
                st.subheader("Data Preview")
                filtered_df = render_data_explorer(df)
                render_charts(filtered_df, px)
                render_downloads(result["exports"], summary)
                render_history()
    else:
        with stats_placeholder:
            render_metrics(
                {
                    "total_products": 0,
                    "average_price": 0,
                    "top_category": "Ready",
                    "duplicates_removed": 0,
                    "average_rating": 0,
                },
                {"pages_scraped": 0, "duration": 0, "success_rate": 0},
            )
        render_empty_state()


def render_metrics(stats: dict, result: dict) -> None:
    import streamlit as st

    labels = [
        ("Total Products", stats["total_products"]),
        ("Average Price", stats["average_price"]),
        ("Top Category", stats["top_category"]),
        ("Duplicates Removed", stats["duplicates_removed"]),
        ("Average Rating", stats["average_rating"]),
        ("Pages Scraped", result.get("pages_scraped", 0)),
        ("Time Taken", f"{result.get('duration', 0)}s"),
        ("Success Rate", f"{result.get('success_rate', 0)}%"),
    ]
    cards = "".join(
        f"<div class='metric-card'><div class='metric-label'>{label}</div>"
        f"<div class='metric-value'>{value}</div></div>"
        for label, value in labels
    )
    st.markdown(f"<div class='metric-grid'>{cards}</div>", unsafe_allow_html=True)


def render_live_terminal(events: list[str], placeholder) -> None:
    lines = "\n".join(
        f"<div class='terminal-line'><span>Complete</span><p>{event}</p></div>"
        for event in events[-6:]
    )
    placeholder.markdown(f"<div class='live-terminal'>{lines}</div>", unsafe_allow_html=True)


def render_mode_badges() -> None:
    import streamlit as st

    st.markdown(
        """
        <div class='mode-badges'>
          <span class='mode-badge auto'>Auto</span>
          <span class='mode-badge selenium'>Selenium</span>
          <span class='mode-badge soup'>BeautifulSoup</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state() -> None:
    import streamlit as st

    st.markdown(
        """
        <div class='empty-state'>
          <div class='empty-title'>Start scraping to generate reports and analytics</div>
          <div class='empty-copy'>Enter a product listing URL, choose pages, and DataMiner Pro will build a clean dataset, charts, insights, and downloadable reports.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_no_data_guidance(result: dict) -> None:
    import streamlit as st

    url = result.get("url", "")
    host = urlparse(url).netloc or "this website"
    diagnostics = result.get("diagnostics", [])
    primary = diagnostics[-1] if diagnostics else {}
    status = primary.get("status", "no_products_detected")
    message = primary.get("message", "No product records were detected.")
    advice = diagnostic_advice(status, result.get("mode", "auto"), host)
    steps = "".join(f"<li>{step}</li>" for step in advice["steps"])
    st.markdown(
        f"""
        <div class='no-data-panel'>
          <div class='diagnostic-eyebrow'>{advice["label"]}</div>
          <strong>No products were extracted from {host}</strong>
          <p>{message}</p>
          <div class='try-box'>
            <b>Try these sidebar settings</b>
            <ol>{steps}</ol>
          </div>
          <div class='stop-box'>{advice["final_note"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if diagnostics:
        with st.expander("Technical diagnostic details"):
            st.dataframe(pd.DataFrame(diagnostics), use_container_width=True, hide_index=True)


def render_success_panel(result: dict) -> None:
    import streamlit as st

    export_names = ", ".join(path.name for path in result.get("exports", {}).values()) or "No exports selected"
    st.markdown(
        f"""
        <div class='success-panel'>
          <strong>Report generated successfully</strong>
          <span>{result.get('pages_scraped', 0)} pages scraped in {result.get('duration', 0)}s. Files: {export_names}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_insights(summary: str, insights: list[str]) -> None:
    import streamlit as st

    insight_items = "".join(f"<li>{item}</li>" for item in insights)
    st.markdown(
        f"""
        <div class='insight-grid'>
          <div class='insight-card'>
            <div class='section-label'>AI Report Summary</div>
            <p>{summary}</p>
          </div>
          <div class='insight-card'>
            <div class='section-label'>Smart Insights</div>
            <ul>{insight_items}</ul>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_categorization_panel(df: pd.DataFrame) -> None:
    import streamlit as st

    categories = sorted([category for category in df["category"].dropna().unique().tolist() if category])
    category_text = "".join(f"<span class='category-chip'>{category}</span>" for category in categories[:8])
    st.markdown(
        f"""
        <div class='categorization-panel'>
          <strong>AI Categorization Active</strong>
          <span>Detected Categories</span>
          <div class='category-row'>{category_text or "<span class='category-chip'>General</span>"}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_data_explorer(df: pd.DataFrame) -> pd.DataFrame:
    import streamlit as st

    with st.expander("Filters and table controls", expanded=True):
        search = st.text_input("Search products", placeholder="Search title, brand, category, URL")
        categories = sorted([category for category in df["category"].dropna().unique().tolist() if category])
        selected_categories = st.multiselect("Category filter", categories, default=categories)

        price_values = pd.to_numeric(df["price"], errors="coerce").dropna()
        rating_values = pd.to_numeric(df["rating"], errors="coerce").dropna()
        col_1, col_2, col_3 = st.columns(3)
        if not price_values.empty:
            price_range = col_1.slider(
                "Price range",
                min_value=float(price_values.min()),
                max_value=float(price_values.max()),
                value=(float(price_values.min()), float(price_values.max())),
            )
        else:
            price_range = None
        if not rating_values.empty:
            rating_range = col_2.slider(
                "Rating range",
                min_value=0.0,
                max_value=5.0,
                value=(0.0, 5.0),
                step=0.5,
            )
        else:
            rating_range = None
        page_size = col_3.selectbox("Rows per page", [10, 20, 50, 100], index=1)

    filtered = df.copy()
    if search:
        mask = filtered.astype(str).apply(lambda row: row.str.contains(search, case=False, na=False).any(), axis=1)
        filtered = filtered[mask]
    if selected_categories:
        filtered = filtered[filtered["category"].isin(selected_categories)]
    if price_range:
        prices = pd.to_numeric(filtered["price"], errors="coerce")
        filtered = filtered[prices.between(price_range[0], price_range[1]) | prices.isna()]
    if rating_range:
        ratings = pd.to_numeric(filtered["rating"], errors="coerce")
        filtered = filtered[ratings.between(rating_range[0], rating_range[1]) | ratings.isna()]

    total_pages = max(1, (len(filtered) + page_size - 1) // page_size)
    page = st.number_input("Page", min_value=1, max_value=total_pages, value=1, step=1)
    start = (int(page) - 1) * page_size
    end = start + page_size
    st.caption(f"Showing {min(end, len(filtered))} of {len(filtered)} filtered rows")
    st.dataframe(filtered.iloc[start:end], use_container_width=True, height=380)
    return filtered


def render_charts(df: pd.DataFrame, px) -> None:
    import streamlit as st

    if df.empty:
        st.info("No records found yet. Try custom selectors if the target page has unusual markup.")
        return

    st.subheader("Analytics Charts")
    chart_col_1, chart_col_2, chart_col_3 = st.columns(3)
    price_data = df.dropna(subset=["price"])
    if not price_data.empty:
        chart_col_1.plotly_chart(
            px.histogram(price_data, x="price", nbins=20, title="Price Distribution"),
            use_container_width=True,
        )
    rating_data = df.dropna(subset=["rating"])
    if not rating_data.empty:
        chart_col_2.plotly_chart(
            px.histogram(rating_data, x="rating", nbins=10, title="Rating Analysis"),
            use_container_width=True,
        )
    category_data = df["category"].replace("", "General").value_counts().reset_index()
    category_data.columns = ["category", "count"]
    chart_col_3.plotly_chart(
        px.pie(category_data, names="category", values="count", title="Category Breakdown"),
        use_container_width=True,
    )


def render_downloads(exports: dict[str, Path], summary: str) -> None:
    import streamlit as st

    st.subheader("Download Center")
    cols = st.columns(3)
    if "csv" in exports:
        cols[0].download_button(
            "Download CSV",
            data=exports["csv"].read_bytes(),
            file_name=exports["csv"].name,
            mime="text/csv",
            use_container_width=True,
        )
    if "excel" in exports:
        cols[1].download_button(
            "Download Excel",
            data=exports["excel"].read_bytes(),
            file_name=exports["excel"].name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    cols[2].download_button(
        "Download Analytics Report",
        data=summary.encode("utf-8"),
        file_name="dataminer_ai_summary.txt",
        mime="text/plain",
        use_container_width=True,
    )


def render_history() -> None:
    import streamlit as st

    history = st.session_state.get("scrape_history", [])
    if not history:
        return
    st.subheader("Recent Scrapes")
    st.dataframe(pd.DataFrame(history[-6:]), use_container_width=True, hide_index=True)


def add_history(result: dict) -> None:
    import streamlit as st

    parsed = urlparse(result.get("url", ""))
    st.session_state.scrape_history.append(
        {
            "Time": result.get("scraped_at", ""),
            "Website": parsed.netloc or result.get("url", ""),
            "Mode": result.get("mode", "auto"),
            "Rows": len(result.get("dataframe", [])),
            "Success": f"{result.get('success_rate', 0)}%",
        }
    )


def detect_site_type(url: str) -> str:
    parsed = urlparse(url)
    text = f"{parsed.netloc} {parsed.path}".lower()
    ecommerce_words = ("shop", "store", "product", "cart", "books", "amazon", "ebay")
    real_estate_words = ("property", "real-estate", "homes", "zillow", "realtor")
    lead_words = ("directory", "companies", "leads", "agency")
    if any(word in text for word in ecommerce_words):
        return "E-commerce Store"
    if any(word in text for word in real_estate_words):
        return "Real Estate Listings"
    if any(word in text for word in lead_words):
        return "Lead Directory"
    return "Product or Listing Page"


def selector_preset_values(preset: str) -> dict[str, str]:
    presets = {
        "Amazon-style listing": {
            "card": "[data-component-type='s-search-result']",
            "title": "h2 a span",
            "price": ".a-price .a-offscreen",
            "rating": ".a-icon-alt",
            "link": "h2 a",
        },
        "Books to Scrape": {
            "card": "article.product_pod",
            "title": "h3 a",
            "price": ".price_color",
            "rating": ".star-rating",
            "link": "h3 a",
        },
        "Generic product cards": {
            "card": "[class*='product'], [class*='card'], [data-testid*='product']",
            "title": "h1, h2, h3, [class*='title'], [class*='name']",
            "price": "[class*='price'], [data-testid*='price']",
            "rating": "[class*='rating'], [aria-label*='rating' i]",
            "link": "a[href]",
        },
    }
    return presets.get(preset, {"card": "", "title": "", "price": "", "rating": "", "link": ""})


def diagnostic_advice(status: str, mode: str, host: str) -> dict:
    if status == "blocked_or_captcha":
        return {
            "label": "Website protection detected",
            "steps": [
                "Try Scraping Mode: dynamic once, because some pages need JavaScript rendering.",
                "If the same warning appears, the website is likely blocking automated public scraping.",
                "Use a different public listing page, official API, exported feed, or ask the site owner/client for allowed data access.",
            ],
            "final_note": f"If {host} keeps showing CAPTCHA or bot checks, DataMiner Pro will clearly stop here instead of pretending data exists.",
        }
    if status == "thin_html":
        return {
            "label": "Page did not return enough HTML",
            "steps": [
                "Switch Scraping Mode to dynamic and run again.",
                "Use a category/search/listing URL instead of a single product page.",
                "If dynamic mode also returns no data, this site may require login, cookies, or may block scraping.",
            ],
            "final_note": "Thin HTML usually means the browser must render the page first, or the server did not allow the scraper to see the real page.",
        }
    if status == "request_failed":
        return {
            "label": "Request failed",
            "steps": [
                "Check that the URL opens normally in your browser.",
                "Try Scraping Mode: dynamic.",
                "Reduce pages to 1 and test again.",
            ],
            "final_note": "If the website blocks requests from automated tools, use an approved API/feed or custom client-side access.",
        }
    return {
        "label": "Selectors may need adjustment",
        "steps": [
            "Keep Scraping Mode on auto first, then try dynamic.",
            "Open Custom Selectors and choose a preset such as Amazon-style listing or Generic product cards.",
            "Make sure the URL is a listing/category/search page with multiple visible items.",
            "If no preset works, inspect the website HTML and enter card, title, price, rating, and link selectors manually.",
        ],
        "final_note": "If selectors are correct but the page still returns no rows, the site may not publicly allow scraping.",
    }


def generate_insights(df: pd.DataFrame, stats: dict, result: dict) -> list[str]:
    if df.empty:
        return ["No records were found. Try custom selectors or dynamic mode."]

    insights = []
    avg_price = stats.get("average_price", 0)
    avg_rating = stats.get("average_rating", 0)
    top_category = stats.get("top_category", "General")

    if avg_price:
        price_message = "Average product price is relatively high." if avg_price >= 50 else "Average product price is in an accessible range."
        insights.append(price_message)
    insights.append(f"Most products belong to the {top_category} category.")
    if avg_rating:
        rating_message = "Ratings trend toward strong satisfaction." if avg_rating >= 4 else "Ratings trend toward medium satisfaction."
        insights.append(rating_message)
    insights.append(f"Scrape success rate was {result.get('success_rate', 0)}% across {result.get('requested_pages', 0)} requested pages.")
    return insights


def build_ai_summary(df: pd.DataFrame, stats: dict, result: dict, insights: list[str]) -> str:
    if df.empty:
        return "No valid product records were extracted from this run."
    return (
        f"This dataset contains {stats.get('total_products', 0)} products from a detected "
        f"{result.get('site_type', 'listing page')} with an average price of {stats.get('average_price', 0)}. "
        f"{stats.get('top_category', 'General')} is the dominant category, and the average rating is "
        f"{stats.get('average_rating', 0)}. {insights[0]}"
    )


def cli() -> int:
    parser = argparse.ArgumentParser(description="DataMiner Pro web scraper and Excel report generator")
    parser.add_argument("url", help="Website URL to scrape")
    parser.add_argument("--pages", type=int, default=1, help="Number of pages to scrape")
    parser.add_argument("--mode", choices=["auto", "static", "dynamic"], default="auto")
    parser.add_argument("--no-csv", action="store_true", help="Disable CSV export")
    parser.add_argument("--no-excel", action="store_true", help="Disable Excel export")
    args = parser.parse_args()

    result = run_pipeline(
        url=args.url,
        pages=args.pages,
        mode=args.mode,
        export_csv_file=not args.no_csv,
        export_excel_file=not args.no_excel,
    )
    print(f"Scraped {len(result['dataframe'])} clean records across {result['pages_scraped']} pages.")
    for label, path in result["exports"].items():
        print(f"{label.upper()}: {path}")
    if result["failed_urls"]:
        print("Failed URLs:")
        for failed_url in result["failed_urls"]:
            print(f"- {failed_url}")
    return 0


def looks_like_cli_run() -> bool:
    return len(sys.argv) > 1 and not sys.argv[1].startswith("-")


if __name__ == "__main__":
    if looks_like_cli_run():
        raise SystemExit(cli())
    render_dashboard()
