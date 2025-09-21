"""
应用配置
"""
import os
from typing import List, Dict, Optional
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - 兼容缺少python-dotenv的环境
    def load_dotenv(*args, **kwargs):  # type: ignore
        return False

load_dotenv()

try:
    from pydantic import BaseSettings, Field
    _PYDANTIC_AVAILABLE = True
except ImportError:  # pragma: no cover - 兼容缺少pydantic的环境
    BaseSettings = object
    Field = None  # type: ignore
    _PYDANTIC_AVAILABLE = False


def _env_bool(key: str, default: bool) -> bool:
    value = os.getenv(key)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


if _PYDANTIC_AVAILABLE:

    class Settings(BaseSettings):
        """应用设置"""

        app_name: str = "GitHub Investment Analyzer"
        app_version: str = "1.0.0"
        debug: bool = Field(default=False, env="DEBUG")

        api_host: str = Field(default="0.0.0.0", env="API_HOST")
        api_port: int = Field(default=8000, env="API_PORT")
        api_prefix: str = "/api/v1"

        github_token: str = Field(default="", env="GITHUB_TOKEN")
        github_app_id: Optional[str] = Field(None, env="GITHUB_APP_ID")
        github_app_private_key: Optional[str] = Field(None, env="GITHUB_APP_PRIVATE_KEY")

        database_url: str = Field(default="sqlite:///./github_analyzer.db", env="DATABASE_URL")
        database_pool_size: int = Field(default=20, env="DB_POOL_SIZE")
        database_max_overflow: int = Field(default=40, env="DB_MAX_OVERFLOW")

        redis_url: str = Field(default="redis://localhost:6379/0", env="REDIS_URL")

        influxdb_url: str = Field(default="http://localhost:8086", env="INFLUXDB_URL")
        influxdb_token: Optional[str] = Field(None, env="INFLUXDB_TOKEN")
        influxdb_org: str = Field(default="github-analyzer", env="INFLUXDB_ORG")
        influxdb_bucket: str = Field(default="metrics", env="INFLUXDB_BUCKET")

        libraries_io_api_key: Optional[str] = Field(None, env="LIBRARIES_IO_API_KEY")

        analysis_time_window_days: int = 90
        min_stars_threshold: int = 50
        min_contributors_threshold: int = 3

        fortune_500_domains: List[str] = [
            "microsoft.com", "google.com", "amazon.com", "apple.com", "meta.com",
            "ibm.com", "oracle.com", "salesforce.com", "walmart.com", "jpmorgan.com",
            "bankofamerica.com", "wells-fargo.com", "cisco.com", "intel.com", "nvidia.com",
            "adobe.com", "netflix.com", "paypal.com", "mastercard.com", "visa.com",
            "boeing.com", "disney.com", "nike.com", "starbucks.com", "mcdonalds.com",
            "coca-cola.com", "pepsi.com", "pg.com", "jnj.com", "pfizer.com"
        ]

        scoring_weights: Dict[str, float] = {
            "growth": 0.25,
            "community": 0.20,
            "enterprise": 0.20,
            "technical": 0.15,
            "business": 0.20
        }

        scheduler_enabled: bool = Field(default=False, env="SCHEDULER_ENABLED")
        data_collection_interval_hours: int = 6
        analysis_interval_hours: int = 24

        metrics_enabled: bool = Field(default=True, env="METRICS_ENABLED")
        metrics_port: int = Field(default=9090, env="METRICS_PORT")

        log_level: str = Field(default="INFO", env="LOG_LEVEL")
        log_format: str = "json"

        cache_ttl_seconds: int = 3600

        rate_limit_enabled: bool = True
        rate_limit_requests_per_hour: int = 5000

        offline_mode: bool = Field(default=True, env="OFFLINE_MODE")

        webhook_url: Optional[str] = Field(None, env="WEBHOOK_URL")
        alert_threshold_stars: int = 1000
        alert_threshold_growth_rate: float = 0.2

        class Config:
            env_file = ".env"
            case_sensitive = False

    settings = Settings()

else:

    class Settings:
        """简化的设置对象，用于缺少pydantic时的降级运行"""

        def __init__(self):
            self.app_name = os.getenv("APP_NAME", "GitHub Investment Analyzer")
            self.app_version = "1.0.0"
            self.debug = _env_bool("DEBUG", False)

            self.api_host = os.getenv("API_HOST", "0.0.0.0")
            self.api_port = int(os.getenv("API_PORT", "8000"))
            self.api_prefix = "/api/v1"

            self.github_token = os.getenv("GITHUB_TOKEN", "")
            self.github_app_id = os.getenv("GITHUB_APP_ID")
            self.github_app_private_key = os.getenv("GITHUB_APP_PRIVATE_KEY")

            self.database_url = os.getenv("DATABASE_URL", "sqlite:///./github_analyzer.db")
            self.database_pool_size = int(os.getenv("DB_POOL_SIZE", "20"))
            self.database_max_overflow = int(os.getenv("DB_MAX_OVERFLOW", "40"))

            self.redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

            self.influxdb_url = os.getenv("INFLUXDB_URL", "http://localhost:8086")
            self.influxdb_token = os.getenv("INFLUXDB_TOKEN")
            self.influxdb_org = os.getenv("INFLUXDB_ORG", "github-analyzer")
            self.influxdb_bucket = os.getenv("INFLUXDB_BUCKET", "metrics")

            self.libraries_io_api_key = os.getenv("LIBRARIES_IO_API_KEY")

            self.analysis_time_window_days = 90
            self.min_stars_threshold = 50
            self.min_contributors_threshold = 3

            self.fortune_500_domains = [
                "microsoft.com", "google.com", "amazon.com", "apple.com", "meta.com",
                "ibm.com", "oracle.com", "salesforce.com", "walmart.com", "jpmorgan.com",
                "bankofamerica.com", "wells-fargo.com", "cisco.com", "intel.com", "nvidia.com",
                "adobe.com", "netflix.com", "paypal.com", "mastercard.com", "visa.com",
                "boeing.com", "disney.com", "nike.com", "starbucks.com", "mcdonalds.com",
                "coca-cola.com", "pepsi.com", "pg.com", "jnj.com", "pfizer.com"
            ]

            self.scoring_weights = {
                "growth": 0.25,
                "community": 0.20,
                "enterprise": 0.20,
                "technical": 0.15,
                "business": 0.20
            }

            self.scheduler_enabled = _env_bool("SCHEDULER_ENABLED", False)
            self.data_collection_interval_hours = 6
            self.analysis_interval_hours = 24

            self.metrics_enabled = _env_bool("METRICS_ENABLED", True)
            self.metrics_port = int(os.getenv("METRICS_PORT", "9090"))

            self.log_level = os.getenv("LOG_LEVEL", "INFO")
            self.log_format = "json"

            self.cache_ttl_seconds = 3600

            self.rate_limit_enabled = True
            self.rate_limit_requests_per_hour = 5000

            self.offline_mode = _env_bool("OFFLINE_MODE", True)

            self.webhook_url = os.getenv("WEBHOOK_URL")
            self.alert_threshold_stars = int(os.getenv("ALERT_THRESHOLD_STARS", "1000"))
            self.alert_threshold_growth_rate = float(os.getenv("ALERT_THRESHOLD_GROWTH_RATE", "0.2"))

    settings = Settings()


if not settings.github_token and not settings.offline_mode:
    raise ValueError("GITHUB_TOKEN environment variable is required")