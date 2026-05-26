from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional during bare smoke tests
    load_dotenv = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]

if load_dotenv:
    load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class AppConfig:
    project_root: Path = PROJECT_ROOT
    output_dir: Path = PROJECT_ROOT / os.getenv("DATAMINER_OUTPUT_DIR", "output")
    reports_dir: Path = output_dir / "reports"
    csv_dir: Path = output_dir / "csv"
    logs_dir: Path = PROJECT_ROOT / "logs"
    screenshots_dir: Path = PROJECT_ROOT / "screenshots"
    log_level: str = os.getenv("DATAMINER_LOG_LEVEL", "INFO")
    request_timeout: int = int(os.getenv("DATAMINER_REQUEST_TIMEOUT", "20"))
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
    min_delay_seconds: float = 0.8
    max_delay_seconds: float = 2.0

    def ensure_directories(self) -> None:
        for path in (
            self.output_dir,
            self.reports_dir,
            self.csv_dir,
            self.logs_dir,
            self.screenshots_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


config = AppConfig()
config.ensure_directories()
