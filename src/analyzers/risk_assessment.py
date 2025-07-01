"""
风险评估模块
"""
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple
from collections import defaultdict
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..models.database_models import Repository, Contributor, RepositoryContributor, Commit, StarHistory
import structlog

logger = structlog.get_logger()

class RiskAssessment:
    """风险评估器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        
        # 风险阈值配置
        self.thresholds = {
            'bus_factor_critical': 2,
            'bus_factor_warning': 3,
            'star_inflation_threshold': 0.3,  # 30%的星标来自低质量账户
            'technical_debt_high': 0.7,
            'license_risk_high': ['GPL-3.0', 'AGPL-3.0'],
            'dependency_risk_threshold': 5  # 高风险依赖数量
        }
    
    def assess_risks(self, repository_id: str) -> Dict[str, any]:
        """
        评估仓库的各类风险
        
        Returns:
            包含风险评估结果的字典
        """
        repo = self.db.query(Repository).filter_by(id=repository_id).first()
        if not repo:
            raise ValueError(f"Repository {repository_id} not found")
        
        # 评估各类风险
        bus_factor = self._calculate_bus_factor(repo)
        star_inflation = self._detect_star_inflation(repo)
        technical_debt = self._assess_technical_debt(repo)
        license_risks = self._assess_license_risks(repo)
        sustainability = self._assess_sustainability(repo)
        
        # 计算综合风险分数
        overall_risk = self._calculate_overall_risk(
            bus_factor,
            star_inflation,
            technical_debt,
            license_risks,
            sustainability
        )
        
        # 生成风险因素列表
        risk_factors = self._identify_risk_factors(
            bus_factor,
            star_inflation,
            technical_debt,
            license_risks,
            sustainability
        )
        
        return {
            "overall_risk_score": overall_risk,
            "risk_level": self._get_risk_level(overall_risk),
            "bus_factor": bus_factor["bus_factor"],
            "star_inflation_risk": star_inflation["inflation_risk"],
            "technical_debt_score": technical_debt["debt_score"],
            "license_risk": license_risks["risk_score"],
            "sustainability_risk": sustainability["risk_score"],
            "risk_factors": risk_factors,
            "mitigation_recommendations": self._generate_mitigation_recommendations(risk_factors),
            "assessed_at": datetime.utcnow().isoformat()
        }
    
    def _calculate_bus_factor(self, repo: Repository) -> Dict[str, any]:
        """计算巴士因子（项目对关键人员的依赖度）"""
        # 获取最近6个月的提交数据
        six_months_ago = datetime.utcnow() - timedelta(days=180)
        recent_commits = self.db.query(
            Commit.author_id,
            func.count(Commit.id).label('commit_count')
        ).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > six_months_ago
        ).group_by(
            Commit.author_id
        ).all()
        
        if not recent_commits:
            return {
                "bus_factor": 0,
                "key_contributors": [],
                "contribution_distribution": {},
                "risk_level": "critical"
            }
        
        # 计算每个贡献者的贡献比例
        total_commits = sum(c.commit_count for c in recent_commits)
        contributor_shares = sorted(
            [(c.author_id, c.commit_count / total_commits) for c in recent_commits],
            key=lambda x: x[1],
            reverse=True
        )
        
        # 计算需要多少人才能达到50%的贡献
        cumulative_share = 0
        bus_factor = 0
        key_contributors = []
        
        for contributor_id, share in contributor_shares:
            cumulative_share += share
            bus_factor += 1
            
            # 获取贡献者信息
            contributor = self.db.query(Contributor).filter_by(id=contributor_id).first()
            if contributor:
                key_contributors.append({
                    "login": contributor.login,
                    "contribution_share": round(share, 3),
                    "commits": next(c.commit_count for c in recent_commits if c.author_id == contributor_id)
                })
            
            if cumulative_share >= 0.5:
                break
        
        # 评估风险级别
        if bus_factor <= self.thresholds['bus_factor_critical']:
            risk_level = "critical"
        elif bus_factor <= self.thresholds['bus_factor_warning']:
            risk_level = "high"
        elif bus_factor <= 5:
            risk_level = "medium"
        else:
            risk_level = "low"
        
        return {
            "bus_factor": bus_factor,
            "key_contributors": key_contributors[:10],  # 前10个关键贡献者
            "contribution_distribution": {
                "top_1_share": contributor_shares[0][1] if contributor_shares else 0,
                "top_3_share": sum(s[1] for s in contributor_shares[:3]),
                "top_5_share": sum(s[1] for s in contributor_shares[:5])
            },
            "risk_level": risk_level
        }
    
    def _detect_star_inflation(self, repo: Repository) -> Dict[str, any]:
        """检测虚假星标（星标膨胀）"""
        # 获取最近的星标历史
        recent_stars = self.db.query(StarHistory).filter(
            StarHistory.repository_id == repo.id,
            StarHistory.starred_at > datetime.utcnow() - timedelta(days=90)
        ).limit(1000).all()
        
        if len(recent_stars) < 10:
            return {
                "inflation_risk": 0,
                "suspicious_patterns": [],
                "quality_score": 1.0
            }
        
        suspicious_patterns = []
        low_quality_stars = 0
        
        # 分析星标模式
        star_times = [s.starred_at for s in recent_stars]
        star_times.sort()
        
        # 检测异常模式
        # 1. 短时间内大量星标
        time_diffs = [(star_times[i+1] - star_times[i]).total_seconds() 
                      for i in range(len(star_times)-1)]
        
        if time_diffs:
            avg_diff = np.mean(time_diffs)
            std_diff = np.std(time_diffs)
            
            # 检测异常快速的星标
            burst_count = sum(1 for diff in time_diffs if diff < avg_diff - 2*std_diff)
            if burst_count > len(time_diffs) * 0.1:  # 超过10%的异常快速星标
                suspicious_patterns.append({
                    "type": "burst_starring",
                    "severity": "high",
                    "details": f"{burst_count} potential burst stars detected"
                })
        
        # 2. 分析星标用户质量
        for star in recent_stars[:500]:  # 分析最近500个
            # 低质量指标
            if star.user_followers == 0:
                low_quality_stars += 0.5
            if not star.user_company:
                low_quality_stars += 0.3
            if star.user_type != "User":
                low_quality_stars += 0.2
        
        quality_ratio = low_quality_stars / len(recent_stars[:500])
        
        # 3. 检测星标增长与活动的相关性
        # 获取同期的提交活动
        commits_count = self.db.query(func.count(Commit.id)).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > datetime.utcnow() - timedelta(days=90)
        ).scalar()
        
        stars_to_commits_ratio = len(recent_stars) / (commits_count + 1)
        if stars_to_commits_ratio > 10:  # 星标数是提交数的10倍以上
            suspicious_patterns.append({
                "type": "activity_mismatch",
                "severity": "medium",
                "details": f"Stars to commits ratio: {stars_to_commits_ratio:.1f}"
            })
        
        # 计算膨胀风险分数
        inflation_risk = 0
        
        if quality_ratio > self.thresholds['star_inflation_threshold']:
            inflation_risk += 0.4
        
        if suspicious_patterns:
            inflation_risk += 0.3 * len(suspicious_patterns)
        
        if stars_to_commits_ratio > 20:
            inflation_risk += 0.3
        
        inflation_risk = min(inflation_risk, 1.0)
        
        return {
            "inflation_risk": round(inflation_risk, 3),
            "suspicious_patterns": suspicious_patterns,
            "quality_score": round(1 - quality_ratio, 3),
            "stars_to_activity_ratio": round(stars_to_commits_ratio, 2),
            "low_quality_percentage": round(quality_ratio * 100, 1)
        }
    
    def _assess_technical_debt(self, repo: Repository) -> Dict[str, any]:
        """评估技术债务"""
        # 简化的技术债务评估
        debt_indicators = {
            "old_dependencies": 0,
            "code_complexity": 0,
            "test_coverage": 0,
            "documentation_debt": 0,
            "refactoring_needs": 0
        }
        
        # 1. 检查项目年龄与更新频率
        project_age_days = (datetime.utcnow() - repo.created_at).days
        days_since_update = (datetime.utcnow() - repo.updated_at).days
        
        if days_since_update > 180:  # 6个月没更新
            debt_indicators["old_dependencies"] = 0.8
        elif days_since_update > 90:  # 3个月没更新
            debt_indicators["old_dependencies"] = 0.4
        
        # 2. 检查问题积压
        open_issues = repo.open_issues_count
        if open_issues > 100:
            debt_indicators["refactoring_needs"] = min(open_issues / 200, 1.0)
        
        # 3. 代码复杂度（基于仓库大小和贡献者数量的简单估算）
        # 实际应该使用代码分析工具
        if project_age_days > 365 * 3:  # 3年以上的项目
            debt_indicators["code_complexity"] = 0.6
        
        # 计算总体技术债务分数
        debt_score = np.mean(list(debt_indicators.values()))
        
        return {
            "debt_score": round(debt_score, 3),
            "debt_indicators": debt_indicators,
            "estimated_remediation_effort": self._estimate_remediation_effort(debt_score),
            "priority_areas": self._identify_priority_areas(debt_indicators)
        }
    
    def _assess_license_risks(self, repo: Repository) -> Dict[str, any]:
        """评估许可证风险"""
        license_name = repo.license or "No License"
        
        risk_assessment = {
            "current_license": license_name,
            "risk_score": 0,
            "compatibility_issues": [],
            "commercial_use_allowed": True,
            "attribution_required": False,
            "copyleft": False
        }
        
        # 评估不同许可证的风险
        if license_name in self.thresholds['license_risk_high']:
            risk_assessment["risk_score"] = 0.8
            risk_assessment["copyleft"] = True
            risk_assessment["compatibility_issues"].append("Strong copyleft may limit commercial use")
        elif license_name in ['LGPL-3.0', 'LGPL-2.1']:
            risk_assessment["risk_score"] = 0.5
            risk_assessment["copyleft"] = True
            risk_assessment["compatibility_issues"].append("Weak copyleft requires careful integration")
        elif license_name in ['MIT', 'Apache-2.0', 'BSD-3-Clause']:
            risk_assessment["risk_score"] = 0.1
            risk_assessment["attribution_required"] = True
        elif license_name == "No License":
            risk_assessment["risk_score"] = 0.9
            risk_assessment["commercial_use_allowed"] = False
            risk_assessment["compatibility_issues"].append("No license means all rights reserved")
        
        # 检查依赖许可证（简化版本）
        # 实际需要分析所有依赖的许可证
        risk_assessment["dependency_license_risks"] = []
        
        return risk_assessment
    
    def _assess_sustainability(self, repo: Repository) -> Dict[str, any]:
        """评估项目可持续性"""
        # 获取活动指标
        three_months_ago = datetime.utcnow() - timedelta(days=90)
        
        recent_commits = self.db.query(func.count(Commit.id)).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > three_months_ago
        ).scalar()
        
        active_contributors = self.db.query(
            func.count(func.distinct(Commit.author_id))
        ).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > three_months_ago
        ).scalar()
        
        # 评估可持续性指标
        sustainability_score = 0
        
        # 1. 活动水平
        if recent_commits > 50:
            sustainability_score += 0.3
        elif recent_commits > 20:
            sustainability_score += 0.2
        elif recent_commits > 5:
            sustainability_score += 0.1
        
        # 2. 贡献者多样性
        if active_contributors > 10:
            sustainability_score += 0.3
        elif active_contributors > 5:
            sustainability_score += 0.2
        elif active_contributors > 2:
            sustainability_score += 0.1
        
        # 3. 资金/赞助（简化，实际需要检查赞助信息）
        has_funding = len(repo.topics) > 5  # 简单推断
        if has_funding:
            sustainability_score += 0.2
        
        # 4. 社区参与度
        if repo.forks_count > 100:
            sustainability_score += 0.2
        elif repo.forks_count > 50:
            sustainability_score += 0.1
        
        return {
            "risk_score": round(1 - sustainability_score, 3),
            "sustainability_score": round(sustainability_score, 3),
            "activity_level": "high" if recent_commits > 50 else "medium" if recent_commits > 20 else "low",
            "active_contributors": active_contributors,
            "recent_commits": recent_commits,
            "funding_status": "likely" if has_funding else "unknown"
        }
    
    def _calculate_overall_risk(self, bus_factor: Dict, star_inflation: Dict,
                               technical_debt: Dict, license_risks: Dict,
                               sustainability: Dict) -> float:
        """计算综合风险分数"""
        # 风险权重
        weights = {
            'bus_factor': 0.25,
            'star_inflation': 0.20,
            'technical_debt': 0.20,
            'license': 0.15,
            'sustainability': 0.20
        }
        
        # 标准化风险分数
        risk_scores = {
            'bus_factor': 1 - min(bus_factor['bus_factor'] / 5, 1.0),  # 5人以上低风险
            'star_inflation': star_inflation['inflation_risk'],
            'technical_debt': technical_debt['debt_score'],
            'license': license_risks['risk_score'],
            'sustainability': sustainability['risk_score']
        }
        
        # 计算加权风险
        overall_risk = sum(risk_scores[key] * weights[key] for key in weights)
        
        return round(overall_risk, 3)
    
    def _identify_risk_factors(self, bus_factor: Dict, star_inflation: Dict,
                              technical_debt: Dict, license_risks: Dict,
                              sustainability: Dict) -> List[Dict[str, any]]:
        """识别主要风险因素"""
        risk_factors = []
        
        # 巴士因子风险
        if bus_factor['bus_factor'] <= self.thresholds['bus_factor_critical']:
            risk_factors.append({
                "type": "critical_bus_factor",
                "severity": "critical",
                "description": f"Project depends on only {bus_factor['bus_factor']} key contributors",
                "impact": "Project could stall if key contributors leave"
            })
        
        # 星标膨胀风险
        if star_inflation['inflation_risk'] > 0.5:
            risk_factors.append({
                "type": "star_inflation",
                "severity": "high" if star_inflation['inflation_risk'] > 0.7 else "medium",
                "description": "Potential artificial star inflation detected",
                "impact": "Actual adoption may be lower than indicated"
            })
        
        # 技术债务风险
        if technical_debt['debt_score'] > 0.6:
            risk_factors.append({
                "type": "technical_debt",
                "severity": "high" if technical_debt['debt_score'] > 0.8 else "medium",
                "description": "High technical debt accumulated",
                "impact": "Future development may be slowed"
            })
        
        # 许可证风险
        if license_risks['risk_score'] > 0.5:
            risk_factors.append({
                "type": "license_risk",
                "severity": "high" if license_risks['risk_score'] > 0.7 else "medium",
                "description": f"License {license_risks['current_license']} may limit commercial use",
                "impact": "Potential legal complications for commercialization"
            })
        
        # 可持续性风险
        if sustainability['risk_score'] > 0.6:
            risk_factors.append({
                "type": "sustainability",
                "severity": "high" if sustainability['risk_score'] > 0.8 else "medium",
                "description": "Low project activity and contributor engagement",
                "impact": "Project may become unmaintained"
            })
        
        return sorted(risk_factors, key=lambda x: 
                     {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}[x['severity']])
    
    def _generate_mitigation_recommendations(self, risk_factors: List[Dict]) -> List[Dict[str, str]]:
        """生成风险缓解建议"""
        recommendations = []
        
        for factor in risk_factors:
            if factor['type'] == 'critical_bus_factor':
                recommendations.append({
                    "risk_type": "bus_factor",
                    "recommendation": "Encourage knowledge sharing and documentation",
                    "action": "Require investment contingent on team expansion"
                })
            elif factor['type'] == 'star_inflation':
                recommendations.append({
                    "risk_type": "star_inflation",
                    "recommendation": "Verify actual usage through alternative metrics",
                    "action": "Analyze download stats, fork activity, and real deployments"
                })
            elif factor['type'] == 'technical_debt':
                recommendations.append({
                    "risk_type": "technical_debt",
                    "recommendation": "Allocate resources for refactoring",
                    "action": "Include technical debt reduction in investment terms"
                })
            elif factor['type'] == 'license_risk':
                recommendations.append({
                    "risk_type": "license",
                    "recommendation": "Clarify licensing strategy",
                    "action": "Discuss dual licensing or license change possibilities"
                })
            elif factor['type'] == 'sustainability':
                recommendations.append({
                    "risk_type": "sustainability",
                    "recommendation": "Establish sustainable funding model",
                    "action": "Ensure investment includes community building budget"
                })
        
        return recommendations
    
    def _get_risk_level(self, risk_score: float) -> str:
        """获取风险级别"""
        if risk_score >= 0.7:
            return "Critical"
        elif risk_score >= 0.5:
            return "High"
        elif risk_score >= 0.3:
            return "Medium"
        elif risk_score >= 0.1:
            return "Low"
        else:
            return "Minimal"
    
    def _estimate_remediation_effort(self, debt_score: float) -> str:
        """估算技术债务修复工作量"""
        if debt_score >= 0.7:
            return "6+ months"
        elif debt_score >= 0.5:
            return "3-6 months"
        elif debt_score >= 0.3:
            return "1-3 months"
        else:
            return "< 1 month"
    
    def _identify_priority_areas(self, debt_indicators: Dict[str, float]) -> List[str]:
        """识别优先处理的技术债务领域"""
        # 按分数排序，返回最需要关注的领域
        sorted_areas = sorted(
            debt_indicators.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        return [area for area, score in sorted_areas if score > 0.5]