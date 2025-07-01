"""
API数据模式定义
"""
from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

# 请求模型
class AnalyzeRepositoryRequest(BaseModel):
    """分析仓库请求"""
    owner: str = Field(..., description="Repository owner")
    repo: str = Field(..., description="Repository name")

class BatchAnalysisRequest(BaseModel):
    """批量分析请求"""
    repositories: List[str] = Field(..., description="List of repositories in owner/repo format")

class AddToWatchlistRequest(BaseModel):
    """添加到监控列表请求"""
    repository: str = Field(..., description="Repository in owner/repo format")
    enable_alerts: bool = Field(True, description="Enable alerts for this repository")
    alert_thresholds: Optional[Dict[str, float]] = Field(
        default={
            "min_score": 70,
            "min_growth": 0.2,
            "max_risk": 0.5
        }
    )

# 响应模型
class RepositoryAnalysisResponse(BaseModel):
    """仓库分析响应"""
    repository: Dict[str, Any]
    scores: Dict[str, float]
    metrics: Dict[str, float]
    risks: Dict[str, Any]
    predictions: Dict[str, Any]
    recommendations: List[Dict[str, str]]
    calculated_at: str

class RepositorySearchResult(BaseModel):
    """仓库搜索结果"""
    id: str
    full_name: str
    stars: int
    language: Optional[str]
    investment_score: float
    growth_score: float
    risk_score: float
    last_analyzed: datetime

class RepositoryDetail(BaseModel):
    """仓库详细信息"""
    id: str
    full_name: str
    description: Optional[str]
    stars: int
    forks: int
    language: Optional[str]
    license: Optional[str]
    created_at: datetime
    updated_at: datetime
    latest_score: Optional[float]
    score_details: Optional[Dict[str, Any]]

class BatchAnalysisResponse(BaseModel):
    """批量分析响应"""
    successful: int
    failed: int
    results: List[Dict[str, Any]]
    failures: List[Dict[str, Any]]

class TrendingRepository(BaseModel):
    """趋势仓库"""
    id: str
    full_name: str
    stars: int
    growth_score: float
    investment_score: float
    funding_probability: float
    s_curve_position: str

class WatchlistResponse(BaseModel):
    """监控列表响应"""
    repository_id: str
    repository: str
    alerts_enabled: bool
    threshold_settings: Dict[str, float]
    added_at: datetime

class Alert(BaseModel):
    """投资提醒"""
    id: str
    repository: str
    alert_type: str
    message: str
    score: float
    triggered_at: datetime
    details: Dict[str, Any]

class InvestmentSummaryReport(BaseModel):
    """投资摘要报告"""
    generated_at: datetime
    total_repositories_analyzed: int
    high_potential_count: int
    top_repositories: List[Dict[str, Any]]
    language_distribution: Dict[str, int]
    recommendations: List[str]

# 错误响应
class ErrorResponse(BaseModel):
    """错误响应"""
    error: str
    detail: Optional[str]
    status_code: int