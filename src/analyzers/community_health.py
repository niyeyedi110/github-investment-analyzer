"""
社区健康度分析模块
"""
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..models.database_models import Repository, Contributor, Issue, RepositoryContributor, Commit
import structlog

logger = structlog.get_logger()

class CommunityHealthAnalyzer:
    """社区健康度分析器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
    
    def analyze_community_health(self, repository_id: str) -> Dict[str, float]:
        """
        分析仓库的社区健康度
        
        Returns:
            包含各项社区健康指标的字典
        """
        repo = self.db.query(Repository).filter_by(id=repository_id).first()
        if not repo:
            raise ValueError(f"Repository {repository_id} not found")
        
        # 分析各项指标
        contributor_metrics = self._analyze_contributor_metrics(repo)
        responsiveness_metrics = self._analyze_responsiveness(repo)
        contribution_metrics = self._analyze_contribution_patterns(repo)
        
        # 综合评分
        health_score = self._calculate_health_score(
            contributor_metrics,
            responsiveness_metrics,
            contribution_metrics
        )
        
        return {
            **health_score,
            **contributor_metrics,
            **responsiveness_metrics,
            **contribution_metrics,
            "analyzed_at": datetime.utcnow().isoformat()
        }
    
    def _analyze_contributor_metrics(self, repo: Repository) -> Dict[str, float]:
        """分析贡献者相关指标"""
        # 获取所有贡献者
        contributors = self.db.query(
            RepositoryContributor,
            Contributor
        ).join(
            Contributor
        ).filter(
            RepositoryContributor.repository_id == repo.id
        ).all()
        
        if not contributors:
            return {
                "total_contributors": 0,
                "core_contributors": 0,
                "contributor_retention": 0,
                "new_contributor_rate": 0
            }
        
        total_contributors = len(contributors)
        
        # 核心贡献者（贡献超过10次）
        core_contributors = sum(
            1 for rc, c in contributors 
            if rc.contributions_count >= 10
        )
        
        # 贡献者留存率（最近3个月仍有贡献）
        three_months_ago = datetime.utcnow() - timedelta(days=90)
        active_contributors = sum(
            1 for rc, c in contributors
            if rc.last_contribution_at and rc.last_contribution_at > three_months_ago
        )
        
        # 新贡献者率（最近3个月加入）
        new_contributors = sum(
            1 for rc, c in contributors
            if rc.first_contribution_at and rc.first_contribution_at > three_months_ago
        )
        
        # 贡献者影响力分析
        total_influence = sum(c.followers_count for rc, c in contributors)
        avg_influence = total_influence / total_contributors if total_contributors > 0 else 0
        
        return {
            "total_contributors": total_contributors,
            "core_contributors": core_contributors,
            "contributor_retention": active_contributors / total_contributors if total_contributors > 0 else 0,
            "new_contributor_rate": new_contributors / total_contributors if total_contributors > 0 else 0,
            "avg_contributor_influence": avg_influence,
            "diversity_score": self._calculate_diversity_score(contributors)
        }
    
    def _analyze_responsiveness(self, repo: Repository) -> Dict[str, float]:
        """分析项目响应性"""
        # 最近的Issues
        recent_issues = self.db.query(Issue).filter(
            Issue.repository_id == repo.id,
            Issue.created_at > datetime.utcnow() - timedelta(days=90)
        ).all()
        
        if not recent_issues:
            return {
                "avg_issue_response_hours": 0,
                "issue_closure_rate": 0,
                "responsiveness_score": 0
            }
        
        # 计算响应时间
        response_times = []
        closed_count = 0
        
        for issue in recent_issues:
            if issue.closed_at:
                closed_count += 1
                response_time = (issue.closed_at - issue.created_at).total_seconds() / 3600
                response_times.append(response_time)
        
        avg_response = sum(response_times) / len(response_times) if response_times else 0
        closure_rate = closed_count / len(recent_issues) if recent_issues else 0
        
        # 响应性评分（24小时内响应满分）
        responsiveness_score = max(0, 1 - (avg_response / 168)) if avg_response > 0 else 0  # 168小时=1周
        
        return {
            "avg_issue_response_hours": avg_response,
            "issue_closure_rate": closure_rate,
            "responsiveness_score": responsiveness_score,
            "open_issues_ratio": (len(recent_issues) - closed_count) / len(recent_issues)
        }
    
    def _analyze_contribution_patterns(self, repo: Repository) -> Dict[str, float]:
        """分析贡献模式"""
        # 获取最近的提交
        recent_commits = self.db.query(Commit).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > datetime.utcnow() - timedelta(days=90)
        ).all()
        
        if not recent_commits:
            return {
                "commit_frequency": 0,
                "external_contribution_ratio": 0,
                "contribution_consistency": 0
            }
        
        # 提交频率（每周）
        weeks = 90 / 7
        commit_frequency = len(recent_commits) / weeks
        
        # 内外贡献比例
        repo_contributors = self.db.query(RepositoryContributor).filter(
            RepositoryContributor.repository_id == repo.id,
            RepositoryContributor.is_core_contributor == True
        ).all()
        
        core_contributor_ids = {rc.contributor_id for rc in repo_contributors}
        
        external_commits = sum(
            1 for commit in recent_commits 
            if commit.author_id not in core_contributor_ids
        )
        
        external_ratio = external_commits / len(recent_commits) if recent_commits else 0
        
        # 贡献一致性（标准差越小越一致）
        # 按周统计提交数
        weekly_commits = {}
        for commit in recent_commits:
            week = commit.committed_at.isocalendar()[1]
            weekly_commits[week] = weekly_commits.get(week, 0) + 1
        
        if weekly_commits:
            avg_weekly = sum(weekly_commits.values()) / len(weekly_commits)
            variance = sum((count - avg_weekly) ** 2 for count in weekly_commits.values()) / len(weekly_commits)
            std_dev = variance ** 0.5
            consistency = max(0, 1 - (std_dev / avg_weekly)) if avg_weekly > 0 else 0
        else:
            consistency = 0
        
        return {
            "commit_frequency": commit_frequency,
            "external_contribution_ratio": external_ratio,
            "contribution_consistency": consistency,
            "avg_commits_per_contributor": len(recent_commits) / len(set(c.author_id for c in recent_commits))
        }
    
    def _calculate_diversity_score(self, contributors: List[tuple]) -> float:
        """计算贡献者多样性分数"""
        if not contributors:
            return 0
        
        # 公司多样性
        companies = set()
        locations = set()
        
        for rc, contributor in contributors:
            if contributor.company:
                companies.add(contributor.company.lower())
            if contributor.location:
                locations.add(contributor.location.lower())
        
        # 多样性评分
        company_diversity = min(len(companies) / 10, 1.0)  # 10家公司满分
        location_diversity = min(len(locations) / 15, 1.0)  # 15个地区满分
        
        return (company_diversity + location_diversity) / 2
    
    def _calculate_health_score(self, contributor_metrics: Dict, 
                               responsiveness_metrics: Dict,
                               contribution_metrics: Dict) -> Dict[str, float]:
        """计算综合健康度评分"""
        # 各项权重
        weights = {
            'contributor_retention': 0.2,
            'responsiveness': 0.25,
            'external_contribution': 0.25,
            'diversity': 0.15,
            'consistency': 0.15
        }
        
        # 计算加权分数
        health_score = (
            contributor_metrics['contributor_retention'] * weights['contributor_retention'] +
            responsiveness_metrics['responsiveness_score'] * weights['responsiveness'] +
            min(contribution_metrics['external_contribution_ratio'] / 0.3, 1.0) * weights['external_contribution'] +
            contributor_metrics['diversity_score'] * weights['diversity'] +
            contribution_metrics['contribution_consistency'] * weights['consistency']
        )
        
        return {
            "community_health_score": round(health_score, 3),
            "health_grade": self._get_health_grade(health_score)
        }
    
    def _get_health_grade(self, score: float) -> str:
        """获取健康度等级"""
        if score >= 0.8:
            return "Excellent"
        elif score >= 0.6:
            return "Good"
        elif score >= 0.4:
            return "Fair"
        elif score >= 0.2:
            return "Poor"
        else:
            return "Critical"