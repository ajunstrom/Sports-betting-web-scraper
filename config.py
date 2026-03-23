from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Betting Odds ----
    the_odds_api_key: str = ""

    # ---- Premium Fantasy Sites ----
    etr_username: str = ""
    etr_password: str = ""

    four_for_four_username: str = ""
    four_for_four_password: str = ""

    fantasylabs_username: str = ""
    fantasylabs_password: str = ""

    dobberhockey_username: str = ""
    dobberhockey_password: str = ""

    rotogrinders_username: str = ""
    rotogrinders_password: str = ""

    # ---- Sport Toggles ----
    enable_nfl: bool = True
    enable_mlb: bool = True
    enable_nhl: bool = True

    # ---- Scheduler Intervals (minutes) ----
    odds_refresh_interval: int = 60
    projections_refresh_interval: int = 360

    # ---- Storage ----
    database_url: str = "sqlite:///./data/sports.db"
    export_dir: str = "./exports"

    # ---- Scraping Behavior ----
    request_timeout: int = 30
    request_delay_seconds: float = 2.0
    max_retries: int = 3
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    # ---- API Server ----
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # ---- Derived properties ----
    @property
    def enabled_sports(self) -> list[str]:
        sports = []
        if self.enable_nfl:
            sports.append("nfl")
        if self.enable_mlb:
            sports.append("mlb")
        if self.enable_nhl:
            sports.append("nhl")
        return sports

    @property
    def has_odds_api(self) -> bool:
        return bool(self.the_odds_api_key)

    @property
    def has_etr(self) -> bool:
        return bool(self.etr_username and self.etr_password)

    @property
    def has_four_for_four(self) -> bool:
        return bool(self.four_for_four_username and self.four_for_four_password)

    @property
    def has_fantasylabs(self) -> bool:
        return bool(self.fantasylabs_username and self.fantasylabs_password)

    @property
    def has_dobberhockey(self) -> bool:
        return bool(self.dobberhockey_username and self.dobberhockey_password)

    @property
    def has_rotogrinders(self) -> bool:
        return bool(self.rotogrinders_username and self.rotogrinders_password)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
