from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .cleaner import clean_records
from .exporter import export_csv, export_excel
from .logger import get_logger
from .scraper import WebScraper

logger = get_logger(__name__)

ScheduleFrequency = Literal["hourly", "daily", "weekly"]


@dataclass(frozen=True)
class ScheduledScrape:
    url: str
    pages: int = 1
    frequency: ScheduleFrequency = "daily"
    export_csv_file: bool = True
    export_excel_file: bool = True


class ScrapeScheduler:
    def __init__(self) -> None:
        self.scheduler = BackgroundScheduler()

    def add_job(self, job: ScheduledScrape) -> str:
        trigger = self._trigger_for(job.frequency)
        scheduled = self.scheduler.add_job(
            run_scheduled_scrape,
            trigger=trigger,
            args=[job],
            name=f"DataMiner Pro - {job.url}",
            replace_existing=False,
        )
        logger.info("Scheduled scrape job %s for %s", scheduled.id, job.url)
        return scheduled.id

    def start(self) -> None:
        if not self.scheduler.running:
            self.scheduler.start()

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown()

    @staticmethod
    def _trigger_for(frequency: ScheduleFrequency):
        if frequency == "hourly":
            return IntervalTrigger(hours=1)
        if frequency == "weekly":
            return CronTrigger(day_of_week="mon", hour=9, minute=0)
        return CronTrigger(hour=9, minute=0)


def run_scheduled_scrape(job: ScheduledScrape) -> None:
    logger.info("Running scheduled scrape for %s", job.url)
    result = WebScraper().scrape(job.url, pages=job.pages, mode="auto")
    clean_result = clean_records(result.records)
    if job.export_csv_file:
        export_csv(clean_result.dataframe, "scheduled_dataminer")
    if job.export_excel_file:
        export_excel(clean_result.dataframe, "scheduled_dataminer", clean_result.duplicates_removed)
