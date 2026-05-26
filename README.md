# DataMiner Pro

DataMiner Pro is a portfolio-ready Python web scraping and report generation system. It collects product or listing data from static and dynamic websites, cleans messy rows with Pandas, removes duplicates, and exports professional CSV and styled Excel reports.

## Features

- Static scraping with `requests` and `BeautifulSoup`
- Dynamic scraping with `Selenium` and `webdriver-manager`
- Multi-page scraping with smart page URL generation
- Product/listing parsing for titles, prices, ratings, URLs, images, availability, brand, and category
- Data cleaning with duplicate removal, price normalization, rating normalization, and category inference
- CSV export and styled Excel reports with summary and charts sheets
- Streamlit analytics dashboard with progress tracking, data preview, charts, and download buttons
- APScheduler hooks for hourly, daily, or weekly scraping jobs
- Rotating file logs in `logs/dataminer.log`

## Architecture

```mermaid
flowchart TD
    A["User enters URL"] --> B["Scraper: requests or Selenium"]
    B --> C["Parser: product/listing extraction"]
    C --> D["Cleaner: Pandas validation and normalization"]
    D --> E["Exporter: CSV and Excel"]
    D --> F["Dashboard: stats and charts"]
    G["Scheduler"] --> B
```

## Project Structure

```text
dataminer-pro/
├── main.py
├── requirements.txt
├── README.md
├── .env
├── src/
│   ├── scraper.py
│   ├── parser.py
│   ├── cleaner.py
│   ├── exporter.py
│   ├── scheduler.py
│   ├── config.py
│   ├── logger.py
│   └── utils.py
├── output/
│   ├── reports/
│   └── csv/
├── logs/
├── screenshots/
└── assets/
    └── styles.css
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run the Dashboard

```bash
streamlit run main.py
```

Open the local Streamlit URL, enter a website URL, choose page count and scraping mode, then click **Start Scraping**.

## Run from CLI

```bash
python main.py https://books.toscrape.com/ --pages 1 --mode static
```

Generated files are saved to:

- `output/csv/`
- `output/reports/`

## Recommended Test

Use the public demo store:

```text
https://books.toscrape.com/
```

Expected result: book titles, prices, ratings, product links, CSV export, and a styled Excel workbook.

## Dynamic Websites

For JavaScript-heavy websites, choose `dynamic` mode in the dashboard or CLI. DataMiner Pro will open a headless Chrome session with Selenium, scroll the page, then parse the rendered HTML.

## Scheduling

`src/scheduler.py` provides a reusable `ScrapeScheduler` class:

```python
from src.scheduler import ScrapeScheduler, ScheduledScrape

scheduler = ScrapeScheduler()
scheduler.add_job(ScheduledScrape(url="https://books.toscrape.com/", pages=1, frequency="daily"))
scheduler.start()
```

For deployment, run scheduled jobs in a long-running worker process or use platform cron jobs.

## Deployment

Good deployment targets:

- Streamlit Cloud
- Render
- Railway
- A VPS with cron or APScheduler

For Selenium deployments, make sure Chrome or Chromium is available in the runtime image.

## Future Improvements

- Proxy rotation and anti-bot configuration
- Email delivery for generated Excel reports
- Competitor price tracking history
- AI-generated insights and anomaly detection
- Authentication-aware scraping workflows
