"""
ROSS指数计算模块
Repository Open Source Success Index
"""
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import pandas as pd
from sqlalchemy.orm import Session
from ..models.database_models import Repository, RepositoryMetrics, StarHistory, Contributor
import structlog

logger = structlog.get_logger()

class ROSSIndexCalculator:
    """ROSS指数计算器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        
    def calculate_ross_index(self, repository_id: str, time_window_days: int = 90) -> Dict[str, float]:
        """
        计算仓库的ROSS指数
        
        Args:
            repository_id: 仓库ID
            time_window_days: 计算时间窗口（默认90天）
            
        Returns:
            包含ROSS指数及各项子指标的字典
        """
        repo = self.db.query(Repository).filter_by(id=repository_id).first()
        if not repo:
            raise ValueError(f"Repository {repository_id} not found")
            
        # 获取时间窗口
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=time_window_days)
        
        # 计算各项指标
        star_metrics = self._calculate_star_acceleration(repo, start_date, end_date)
        contributor_metrics = self._calculate_contributor_diversity(repo, start_date, end_date)
        enterprise_metrics = self._calculate_enterprise_adoption(repo, start_date, end_date)
        activity_metrics = self._calculate_activity_metrics(repo, start_date, end_date)
        
        # 组合计算ROSS指数
        ross_index = self._combine_metrics(
            star_metrics,
            contributor_metrics,
            enterprise_metrics,
            activity_metrics
        )
        
        return {
            "ross_index": ross_index,
            "star_acceleration": star_metrics["acceleration"],
            "relative_growth_rate": star_metrics["relative_growth"],
            "contributor_diversity": contributor_metrics["diversity_score"],
            "unique_companies": contributor_metrics["unique_companies"],
            "enterprise_adoption": enterprise_metrics["adoption_score"],
            "fortune_500_contributors": enterprise_metrics["fortune_500_count"],
            "activity_score": activity_metrics["activity_score"],
            "calculated_at": datetime.utcnow().isoformat()
        }
    
    def _calculate_star_acceleration(self, repo: Repository, start_date: datetime, 
                                   end_date: datetime) -> Dict[str, float]:
        """计算星标增长加速度"""
        # 获取星标历史数据
        star_history = self.db.query(StarHistory).filter(
            StarHistory.repository_id == repo.id,
            StarHistory.starred_at.between(start_date, end_date)
        ).order_by(StarHistory.starred_at).all()
        
        if len(star_history) < 10:  # 数据太少
            return {"acceleration": 0.0, "relative_growth": 0.0}
        
        # 将数据转换为时间序列
        df = pd.DataFrame([{
            'date': sh.starred_at,
            'cumulative_stars': i + 1
        } for i, sh in enumerate(star_history)])
        
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')
        
        # 计算日增长率
        daily_growth = df.resample('D').last().fillna(method='ffill')
        daily_growth['growth_rate'] = daily_growth['cumulative_stars'].pct_change()
        
        # 计算加速度（增长率的变化率）
        daily_growth['acceleration'] = daily_growth['growth_rate'].diff()
        
        # 计算平均加速度
        avg_acceleration = daily_growth['acceleration'].mean()
        
        # 计算相对增长率（相对于仓库年龄）
        repo_age_days = (end_date - repo.created_at).days
        total_stars = repo.stars_count
        relative_growth = (len(star_history) / time_window_days) / (total_stars / repo_age_days) if repo_age_days > 0 else 0
        
        # 标准化分数
        acceleration_score = self._normalize_score(avg_acceleration * 1000, 0, 10)
        
        return {
            "acceleration": acceleration_score,
            "relative_growth": min(relative_growth, 5.0),  # Cap at 5x
            "daily_avg_stars": len(star_history) / time_window_days
        }
    
    def _calculate_contributor_diversity(self, repo: Repository, start_date: datetime,
                                       end_date: datetime) -> Dict[str, float]:
        """计算贡献者多样性"""
        # 获取时间窗口内的贡献者
        recent_contributors = self.db.query(Contributor).join(
            Repository.contributors
        ).filter(
            Repository.id == repo.id
        ).all()
        
        if not recent_contributors:
            return {"diversity_score": 0.0, "unique_companies": 0}
        
        # 分析贡献者公司分布
        companies = set()
        email_domains = set()
        influential_contributors = 0
        
        for contributor in recent_contributors:
            # 公司信息
            if contributor.company:
                companies.add(contributor.company.lower())
            
            # 邮箱域名
            if contributor.email and '@' in contributor.email:
                domain = contributor.email.split('@')[1].lower()
                email_domains.add(domain)
            
            # 影响力贡献者（followers > 100）
            if contributor.followers_count > 100:
                influential_contributors += 1
        
        # 计算多样性分数
        unique_companies = len(companies)
        unique_domains = len(email_domains)
        
        # 基础多样性分数
        diversity_score = min(unique_companies / 10, 1.0) * 0.4  # 10+家公司满分
        diversity_score += min(unique_domains / 20, 1.0) * 0.3   # 20+个域名满分
        diversity_score += min(influential_contributors / 5, 1.0) * 0.3  # 5+个有影响力贡献者
        
        return {
            "diversity_score": diversity_score,
            "unique_companies": unique_companies,
            "unique_domains": unique_domains,
            "influential_contributors": influential_contributors
        }
    
    def _calculate_enterprise_adoption(self, repo: Repository, start_date: datetime,
                                     end_date: datetime) -> Dict[str, float]:
        """计算企业采用信号"""
        # 财富500强公司列表（示例）
        fortune_500_domains = {
            'microsoft.com', 'google.com', 'amazon.com', 'apple.com', 'meta.com',
            'ibm.com', 'oracle.com', 'salesforce.com', 'walmart.com', 'jpmorgan.com',
            'bankofamerica.com', 'wells-fargo.com', 'cisco.com', 'intel.com', 'nvidia.com'
        }
        
        # 获取贡献者和星标者
        all_users = []
        
        # 贡献者
        contributors = self.db.query(Contributor).join(Repository.contributors).filter(
            Repository.id == repo.id
        ).all()
        all_users.extend(contributors)
        
        # 星标者（最近的）
        recent_stargazers = self.db.query(StarHistory).filter(
            StarHistory.repository_id == repo.id,
            StarHistory.starred_at.between(start_date, end_date)
        ).limit(1000).all()
        
        # 统计企业用户
        enterprise_users = 0
        fortune_500_users = 0
        
        for user in contributors:
            if user.email:
                domain = user.email.split('@')[1].lower() if '@' in user.email else ''
                if domain in fortune_500_domains:
                    fortune_500_users += 1
                elif domain and not domain.endswith('.edu') and domain not in ['gmail.com', 'yahoo.com', 'hotmail.com']:
                    enterprise_users += 1
        
        # 检查星标者中的企业用户
        for star in recent_stargazers:
            if star.user_company and any(f500 in star.user_company.lower() for f500 in ['Microsoft', 'Google', 'Amazon', 'Apple']):
                fortune_500_users += 0.1  # 星标权重较低
        
        # 计算采用分数
        adoption_score = min(fortune_500_users / 3, 1.0) * 0.6  # 3个F500用户满分的60%
        adoption_score += min(enterprise_users / 10, 1.0) * 0.4  # 10个企业用户满分的40%
        
        return {
            "adoption_score": adoption_score,
            "fortune_500_count": int(fortune_500_users),
            "enterprise_count": enterprise_users
        }
    
    def _calculate_activity_metrics(self, repo: Repository, start_date: datetime,
                                  end_date: datetime) -> Dict[str, float]:
        """计算活动指标"""
        # 获取最近的指标数据
        recent_metrics = self.db.query(RepositoryMetrics).filter(
            RepositoryMetrics.repository_id == repo.id,
            RepositoryMetrics.measured_at.between(start_date, end_date)
        ).order_by(RepositoryMetrics.measured_at.desc()).first()
        
        if not recent_metrics:
            return {"activity_score": 0.0}
        
        # 计算活动分数
        activity_score = 0.0
        
        # 提交活动（每周10+次提交满分）
        commit_score = min(recent_metrics.commits_count_weekly / 10, 1.0) * 0.3
        
        # 问题解决速度（平均48小时内解决满分）
        resolution_score = 0.0
        if recent_metrics.avg_issue_resolution_hours:
            resolution_score = max(0, 1 - (recent_metrics.avg_issue_resolution_hours - 48) / 168) * 0.3
        
        # 外部贡献比例（30-40%最佳）
        external_ratio = recent_metrics.external_contribution_ratio or 0
        if 0.3 <= external_ratio <= 0.4:
            external_score = 1.0
        elif external_ratio < 0.3:
            external_score = external_ratio / 0.3
        else:
            external_score = max(0, 1 - (external_ratio - 0.4) / 0.6)
        external_score *= 0.4
        
        activity_score = commit_score + resolution_score + external_score
        
        return {
            "activity_score": activity_score,
            "commit_score": commit_score,
            "resolution_score": resolution_score,
            "external_score": external_score
        }
    
    def _combine_metrics(self, star_metrics: Dict, contributor_metrics: Dict,
                        enterprise_metrics: Dict, activity_metrics: Dict) -> float:
        """组合各项指标计算最终ROSS指数"""
        # 权重配置
        weights = {
            "star_acceleration": 0.25,
            "contributor_diversity": 0.20,
            "enterprise_adoption": 0.25,
            "activity": 0.20,
            "relative_growth": 0.10
        }
        
        # 计算加权分数
        ross_index = (
            star_metrics["acceleration"] * weights["star_acceleration"] +
            contributor_metrics["diversity_score"] * weights["contributor_diversity"] +
            enterprise_metrics["adoption_score"] * weights["enterprise_adoption"] +
            activity_metrics["activity_score"] * weights["activity"] +
            min(star_metrics["relative_growth"] / 5, 1.0) * weights["relative_growth"]
        )
        
        # 标准化到0-100
        ross_index = ross_index * 100
        
        logger.info(f"ROSS Index calculated", 
                   ross_index=ross_index,
                   star_acceleration=star_metrics["acceleration"],
                   contributor_diversity=contributor_metrics["diversity_score"],
                   enterprise_adoption=enterprise_metrics["adoption_score"])
        
        return round(ross_index, 2)
    
    def _normalize_score(self, value: float, min_val: float, max_val: float) -> float:
        """将值标准化到0-1范围"""
        if value <= min_val:
            return 0.0
        elif value >= max_val:
            return 1.0
        else:
            return (value - min_val) / (max_val - min_val)