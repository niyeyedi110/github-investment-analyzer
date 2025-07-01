"""
任务调度器
"""
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
import asyncio
from ..database.connection import db_manager
from ..collectors.repository_collector import RepositoryCollector
from ..analyzers.investment_scorer import InvestmentScorer
from ..config.settings import settings
import structlog

logger = structlog.get_logger()

class TaskScheduler:
    """任务调度器"""
    
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.watchlist = []  # 简化实现，实际应从数据库读取
    
    def start(self):
        """启动调度器"""
        # 数据收集任务
        self.scheduler.add_job(
            self.collect_watchlist_data,
            IntervalTrigger(hours=settings.data_collection_interval_hours),
            id="collect_data",
            name="Collect repository data",
            next_run_time=datetime.now()  # 立即运行一次
        )
        
        # 分析任务
        self.scheduler.add_job(
            self.analyze_repositories,
            IntervalTrigger(hours=settings.analysis_interval_hours),
            id="analyze_repos",
            name="Analyze repositories"
        )
        
        # 趋势检测任务
        self.scheduler.add_job(
            self.detect_trends,
            IntervalTrigger(hours=12),
            id="detect_trends",
            name="Detect trending repositories"
        )
        
        self.scheduler.start()
        logger.info("Scheduler started with {} jobs", len(self.scheduler.get_jobs()))
    
    def shutdown(self):
        """关闭调度器"""
        self.scheduler.shutdown()
        logger.info("Scheduler stopped")
    
    async def collect_watchlist_data(self):
        """收集监控列表中的仓库数据"""
        logger.info("Starting watchlist data collection")
        
        with db_manager.get_session() as db:
            collector = RepositoryCollector(db)
            
            # 从数据库获取需要更新的仓库
            # 这里简化处理，实际应该有watchlist表
            repos_to_update = [
                "microsoft/vscode",
                "facebook/react",
                "kubernetes/kubernetes"
            ]
            
            for repo_name in repos_to_update:
                try:
                    owner, repo = repo_name.split("/")
                    await collector.collect_repository(owner, repo)
                    logger.info(f"Updated repository data", repository=repo_name)
                except Exception as e:
                    logger.error(f"Failed to update repository", 
                               repository=repo_name, error=str(e))
    
    async def analyze_repositories(self):
        """分析仓库投资潜力"""
        logger.info("Starting repository analysis")
        
        with db_manager.get_session() as db:
            # 获取需要分析的仓库
            from ..models.database_models import Repository
            repos = db.query(Repository).filter(
                Repository.stars_count >= settings.min_stars_threshold
            ).all()
            
            scorer = InvestmentScorer(db)
            
            for repo in repos:
                try:
                    scorer.calculate_investment_score(str(repo.id))
                    logger.info(f"Analyzed repository", repository=repo.full_name)
                except Exception as e:
                    logger.error(f"Failed to analyze repository",
                               repository=repo.full_name, error=str(e))
    
    async def detect_trends(self):
        """检测趋势项目"""
        logger.info("Detecting trending repositories")
        
        # 实现趋势检测逻辑
        # 1. 查找增长率高的项目
        # 2. 检测新出现的高潜力项目
        # 3. 发送通知
        pass

def start_scheduler() -> TaskScheduler:
    """启动调度器"""
    scheduler = TaskScheduler()
    scheduler.start()
    return scheduler