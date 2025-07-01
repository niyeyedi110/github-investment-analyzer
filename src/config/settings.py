"""
应用配置
"""
import os
from typing import List, Dict, Optional
from pydantic import BaseSettings, Field
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    """应用设置"""
    
    # 应用基础配置
    app_name: str = "GitHub Investment Analyzer"
    app_version: str = "1.0.0"
    debug: bool = Field(default=False, env="DEBUG")
    
    # API配置
    api_host: str = Field(default="0.0.0.0", env="API_HOST")
    api_port: int = Field(default=8000, env="API_PORT")
    api_prefix: str = "/api/v1"
    
    # GitHub API配置
    github_token: str = Field(..., env="GITHUB_TOKEN")
    github_app_id: Optional[str] = Field(None, env="GITHUB_APP_ID")
    github_app_private_key: Optional[str] = Field(None, env="GITHUB_APP_PRIVATE_KEY")
    
    # 数据库配置
    database_url: str = Field(
        default="postgresql://user:pass@localhost/github_analyzer",
        env="DATABASE_URL"
    )
    database_pool_size: int = Field(default=20, env="DB_POOL_SIZE")
    database_max_overflow: int = Field(default=40, env="DB_MAX_OVERFLOW")
    
    # Redis配置
    redis_url: str = Field(default="redis://localhost:6379/0", env="REDIS_URL")
    
    # InfluxDB配置（时序数据）
    influxdb_url: str = Field(default="http://localhost:8086", env="INFLUXDB_URL")
    influxdb_token: Optional[str] = Field(None, env="INFLUXDB_TOKEN")
    influxdb_org: str = Field(default="github-analyzer", env="INFLUXDB_ORG")
    influxdb_bucket: str = Field(default="metrics", env="INFLUXDB_BUCKET")
    
    # 第三方API配置
    libraries_io_api_key: Optional[str] = Field(None, env="LIBRARIES_IO_API_KEY")
    
    # 分析配置
    analysis_time_window_days: int = 90
    min_stars_threshold: int = 50
    min_contributors_threshold: int = 3
    
    # 财富500强公司域名列表
    fortune_500_domains: List[str] = [
        "microsoft.com", "google.com", "amazon.com", "apple.com", "meta.com",
        "ibm.com", "oracle.com", "salesforce.com", "walmart.com", "jpmorgan.com",
        "bankofamerica.com", "wells-fargo.com", "cisco.com", "intel.com", "nvidia.com",
        "adobe.com", "netflix.com", "paypal.com", "mastercard.com", "visa.com",
        "boeing.com", "disney.com", "nike.com", "starbucks.com", "mcdonalds.com",
        "coca-cola.com", "pepsi.com", "pg.com", "jnj.com", "pfizer.com"
    ]
    
    # 评分权重配置
    scoring_weights: Dict[str, float] = {
        "growth": 0.25,
        "community": 0.20,
        "enterprise": 0.20,
        "technical": 0.15,
        "business": 0.20
    }
    
    # 调度配置
    scheduler_enabled: bool = Field(default=True, env="SCHEDULER_ENABLED")
    data_collection_interval_hours: int = 6
    analysis_interval_hours: int = 24
    
    # 监控配置
    metrics_enabled: bool = Field(default=True, env="METRICS_ENABLED")
    metrics_port: int = Field(default=9090, env="METRICS_PORT")
    
    # 日志配置
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    log_format: str = "json"
    
    # 缓存配置
    cache_ttl_seconds: int = 3600  # 1小时
    
    # 速率限制配置
    rate_limit_enabled: bool = True
    rate_limit_requests_per_hour: int = 5000  # GitHub默认限制
    
    # Webhook配置（用于通知）
    webhook_url: Optional[str] = Field(None, env="WEBHOOK_URL")
    alert_threshold_stars: int = 1000
    alert_threshold_growth_rate: float = 0.2  # 20%月增长
    
    class Config:
        env_file = ".env"
        case_sensitive = False

# 创建全局设置实例
settings = Settings()

# 验证必要配置
if not settings.github_token:
    raise ValueError("GITHUB_TOKEN environment variable is required")