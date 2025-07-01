"""
API路由定义
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime
from ..database.connection import get_db
from ..models.database_models import Repository, InvestmentScore
from ..analyzers.investment_scorer import InvestmentScorer
from ..collectors.repository_collector import RepositoryCollector
from . import schemas
import structlog

logger = structlog.get_logger()

# 创建API路由器
api_router = APIRouter()

# 仓库相关路由
@api_router.post("/repositories/analyze", response_model=schemas.RepositoryAnalysisResponse)
async def analyze_repository(
    request: schemas.AnalyzeRepositoryRequest,
    db: Session = Depends(get_db)
):
    """分析指定的GitHub仓库"""
    try:
        # 收集仓库数据
        collector = RepositoryCollector(db)
        repo_id = await collector.collect_repository(request.owner, request.repo)
        
        # 计算投资评分
        scorer = InvestmentScorer(db)
        analysis = scorer.calculate_investment_score(repo_id)
        
        return schemas.RepositoryAnalysisResponse(**analysis)
    
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to analyze repository: {e}")
        raise HTTPException(status_code=500, detail="Analysis failed")

@api_router.get("/repositories/search", response_model=List[schemas.RepositorySearchResult])
async def search_repositories(
    min_stars: int = Query(100, description="Minimum number of stars"),
    language: Optional[str] = Query(None, description="Programming language"),
    min_score: Optional[float] = Query(None, description="Minimum investment score"),
    limit: int = Query(20, le=100, description="Maximum results to return"),
    db: Session = Depends(get_db)
):
    """搜索高潜力仓库"""
    query = db.query(Repository, InvestmentScore).join(
        InvestmentScore, Repository.id == InvestmentScore.repository_id
    ).filter(
        Repository.stars_count >= min_stars
    )
    
    if language:
        query = query.filter(Repository.language == language)
    
    if min_score:
        query = query.filter(InvestmentScore.total_score >= min_score)
    
    # 按投资评分排序
    query = query.order_by(InvestmentScore.total_score.desc()).limit(limit)
    
    results = []
    for repo, score in query.all():
        results.append(schemas.RepositorySearchResult(
            id=str(repo.id),
            full_name=repo.full_name,
            stars=repo.stars_count,
            language=repo.language,
            investment_score=score.total_score,
            growth_score=score.growth_score,
            risk_score=score.risk_score,
            last_analyzed=score.calculated_at
        ))
    
    return results

@api_router.get("/repositories/{repo_id}", response_model=schemas.RepositoryDetail)
async def get_repository_detail(
    repo_id: str,
    db: Session = Depends(get_db)
):
    """获取仓库详细信息"""
    repo = db.query(Repository).filter_by(id=repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    
    # 获取最新评分
    latest_score = db.query(InvestmentScore).filter_by(
        repository_id=repo_id
    ).order_by(InvestmentScore.calculated_at.desc()).first()
    
    return schemas.RepositoryDetail(
        id=str(repo.id),
        full_name=repo.full_name,
        description=repo.description,
        stars=repo.stars_count,
        forks=repo.forks_count,
        language=repo.language,
        license=repo.license,
        created_at=repo.created_at,
        updated_at=repo.updated_at,
        latest_score=latest_score.total_score if latest_score else None,
        score_details=latest_score.score_details if latest_score else None
    )

# 分析相关路由
@api_router.post("/analysis/batch", response_model=schemas.BatchAnalysisResponse)
async def batch_analyze_repositories(
    request: schemas.BatchAnalysisRequest,
    db: Session = Depends(get_db)
):
    """批量分析多个仓库"""
    results = []
    failures = []
    
    for repo_ref in request.repositories:
        try:
            owner, repo = repo_ref.split("/")
            collector = RepositoryCollector(db)
            repo_id = await collector.collect_repository(owner, repo)
            
            scorer = InvestmentScorer(db)
            analysis = scorer.calculate_investment_score(repo_id)
            
            results.append({
                "repository": repo_ref,
                "score": analysis["scores"]["total"],
                "status": "success"
            })
        
        except Exception as e:
            failures.append({
                "repository": repo_ref,
                "error": str(e),
                "status": "failed"
            })
    
    return schemas.BatchAnalysisResponse(
        successful=len(results),
        failed=len(failures),
        results=results,
        failures=failures
    )

@api_router.get("/analysis/trending", response_model=List[schemas.TrendingRepository])
async def get_trending_repositories(
    time_period: str = Query("week", regex="^(day|week|month)$"),
    limit: int = Query(10, le=50),
    db: Session = Depends(get_db)
):
    """获取趋势仓库（基于ROSS指数增长）"""
    # 这里简化实现，实际应该比较不同时间点的ROSS指数
    trending = db.query(
        Repository,
        InvestmentScore
    ).join(
        InvestmentScore
    ).filter(
        InvestmentScore.growth_score > 0.7  # 高增长
    ).order_by(
        InvestmentScore.growth_score.desc()
    ).limit(limit).all()
    
    results = []
    for repo, score in trending:
        results.append(schemas.TrendingRepository(
            id=str(repo.id),
            full_name=repo.full_name,
            stars=repo.stars_count,
            growth_score=score.growth_score,
            investment_score=score.total_score,
            funding_probability=score.funding_probability_6m,
            s_curve_position=score.s_curve_position
        ))
    
    return results

# 监控相关路由
@api_router.post("/monitoring/watchlist", response_model=schemas.WatchlistResponse)
async def add_to_watchlist(
    request: schemas.AddToWatchlistRequest,
    db: Session = Depends(get_db)
):
    """添加仓库到监控列表"""
    # 这里简化实现，实际应该有专门的watchlist表
    repo = db.query(Repository).filter_by(full_name=request.repository).first()
    if not repo:
        # 如果不存在，先收集
        owner, name = request.repository.split("/")
        collector = RepositoryCollector(db)
        repo_id = await collector.collect_repository(owner, name)
    else:
        repo_id = repo.id
    
    return schemas.WatchlistResponse(
        repository_id=str(repo_id),
        repository=request.repository,
        alerts_enabled=request.enable_alerts,
        threshold_settings=request.alert_thresholds,
        added_at=datetime.utcnow()
    )

@api_router.get("/monitoring/alerts", response_model=List[schemas.Alert])
async def get_recent_alerts(
    limit: int = Query(20, le=100),
    db: Session = Depends(get_db)
):
    """获取最近的投资机会提醒"""
    # 简化实现，查找高分且快速增长的项目
    alerts = db.query(
        Repository,
        InvestmentScore
    ).join(
        InvestmentScore
    ).filter(
        InvestmentScore.total_score > 80,
        InvestmentScore.growth_score > 0.8
    ).order_by(
        InvestmentScore.calculated_at.desc()
    ).limit(limit).all()
    
    results = []
    for repo, score in alerts:
        results.append(schemas.Alert(
            id=str(score.id),
            repository=repo.full_name,
            alert_type="high_potential",
            message=f"High investment potential detected: {repo.full_name}",
            score=score.total_score,
            triggered_at=score.calculated_at,
            details={
                "growth_score": score.growth_score,
                "funding_probability": score.funding_probability_6m,
                "risk_score": score.risk_score
            }
        ))
    
    return results

# 报告相关路由
@api_router.get("/reports/investment-summary", response_model=schemas.InvestmentSummaryReport)
async def get_investment_summary(
    top_n: int = Query(20, description="Number of top repositories to include"),
    db: Session = Depends(get_db)
):
    """获取投资分析摘要报告"""
    # 获取高分项目
    top_repos = db.query(
        Repository,
        InvestmentScore
    ).join(
        InvestmentScore
    ).order_by(
        InvestmentScore.total_score.desc()
    ).limit(top_n).all()
    
    # 统计数据
    total_analyzed = db.query(Repository).count()
    high_potential = db.query(InvestmentScore).filter(
        InvestmentScore.total_score > 70
    ).count()
    
    # 按语言分组
    language_dist = db.query(
        Repository.language,
        func.count(Repository.id)
    ).group_by(Repository.language).all()
    
    return schemas.InvestmentSummaryReport(
        generated_at=datetime.utcnow(),
        total_repositories_analyzed=total_analyzed,
        high_potential_count=high_potential,
        top_repositories=[
            {
                "repository": repo.full_name,
                "score": score.total_score,
                "growth": score.growth_score,
                "risk": score.risk_score
            }
            for repo, score in top_repos
        ],
        language_distribution=dict(language_dist),
        recommendations=[
            "Focus on repositories with consistent growth patterns",
            "Prioritize projects with strong enterprise adoption signals",
            "Monitor repositories approaching critical mass (1000+ stars)"
        ]
    )