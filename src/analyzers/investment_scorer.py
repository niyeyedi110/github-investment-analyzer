"""
投资评分计算模块
综合各项指标计算最终投资评分
"""
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from ..models.database_models import Repository, RepositoryMetrics, InvestmentScore
from .ross_index import ROSSIndexCalculator
from .community_health import CommunityHealthAnalyzer
from .business_viability import BusinessViabilityAnalyzer
from .risk_assessment import RiskAssessment
import structlog

logger = structlog.get_logger()

class InvestmentScorer:
    """投资评分器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        self.ross_calculator = ROSSIndexCalculator(db_session)
        self.community_analyzer = CommunityHealthAnalyzer(db_session)
        self.business_analyzer = BusinessViabilityAnalyzer(db_session)
        self.risk_assessor = RiskAssessment(db_session)
        
        # 可配置的权重
        self.weights = {
            'growth': 0.25,         # 增长指标
            'community': 0.20,      # 社区健康
            'enterprise': 0.20,     # 企业采用
            'technical': 0.15,      # 技术健康
            'business': 0.20        # 商业可行性
        }
    
    def calculate_investment_score(self, repository_id: str) -> Dict[str, any]:
        """
        计算综合投资评分
        
        Args:
            repository_id: 仓库ID
            
        Returns:
            包含评分和详细分析的字典
        """
        repo = self.db.query(Repository).filter_by(id=repository_id).first()
        if not repo:
            raise ValueError(f"Repository {repository_id} not found")
        
        # 计算各项指标
        ross_metrics = self.ross_calculator.calculate_ross_index(repository_id)
        community_metrics = self.community_analyzer.analyze_community_health(repository_id)
        business_metrics = self.business_analyzer.analyze_business_viability(repository_id)
        risk_metrics = self.risk_assessor.assess_risks(repository_id)
        
        # 计算分项得分
        scores = self._calculate_component_scores(
            ross_metrics,
            community_metrics,
            business_metrics,
            risk_metrics
        )
        
        # 计算总分
        total_score = self._calculate_total_score(scores)
        
        # 预测分析
        predictions = self._make_predictions(repo, scores, ross_metrics)
        
        # 保存评分记录
        investment_score = InvestmentScore(
            repository_id=repository_id,
            total_score=total_score,
            growth_score=scores['growth'],
            community_score=scores['community'],
            enterprise_score=scores['enterprise'],
            technical_score=scores['technical'],
            business_score=scores['business'],
            risk_score=risk_metrics['overall_risk_score'],
            bus_factor=risk_metrics['bus_factor'],
            star_inflation_risk=risk_metrics['star_inflation_risk'],
            funding_probability_6m=predictions['funding_probability_6m'],
            s_curve_position=predictions['s_curve_position'],
            score_details={
                'ross_metrics': ross_metrics,
                'community_metrics': community_metrics,
                'business_metrics': business_metrics
            },
            risk_factors=risk_metrics['risk_factors']
        )
        
        self.db.add(investment_score)
        self.db.commit()
        
        # 生成投资建议
        recommendations = self._generate_recommendations(repo, scores, risk_metrics)
        
        return {
            'repository': {
                'name': repo.full_name,
                'stars': repo.stars_count,
                'language': repo.language,
                'created_at': repo.created_at.isoformat()
            },
            'scores': {
                'total': total_score,
                'components': scores,
                'risk_adjusted': total_score * (1 - risk_metrics['overall_risk_score'])
            },
            'metrics': {
                'ross_index': ross_metrics['ross_index'],
                'star_acceleration': ross_metrics['star_acceleration'],
                'contributor_diversity': community_metrics['diversity_score'],
                'enterprise_adoption': ross_metrics['enterprise_adoption'],
                'documentation_quality': business_metrics['documentation_score'],
                'commercial_readiness': business_metrics['commercial_readiness']
            },
            'risks': {
                'overall_risk': risk_metrics['overall_risk_score'],
                'bus_factor': risk_metrics['bus_factor'],
                'star_inflation_risk': risk_metrics['star_inflation_risk'],
                'license_risk': risk_metrics['license_risk'],
                'factors': risk_metrics['risk_factors']
            },
            'predictions': predictions,
            'recommendations': recommendations,
            'calculated_at': datetime.utcnow().isoformat()
        }
    
    def _calculate_component_scores(self, ross_metrics: Dict, community_metrics: Dict,
                                  business_metrics: Dict, risk_metrics: Dict) -> Dict[str, float]:
        """计算各组件得分"""
        # 增长得分 (基于ROSS指数)
        growth_score = ross_metrics['ross_index'] / 100  # ROSS已经是0-100
        
        # 社区得分
        community_score = (
            community_metrics['diversity_score'] * 0.3 +
            community_metrics['responsiveness_score'] * 0.3 +
            community_metrics['contributor_retention'] * 0.2 +
            community_metrics['external_contribution_ratio'] * 0.2
        )
        
        # 企业采用得分
        enterprise_score = ross_metrics['enterprise_adoption']
        
        # 技术健康得分
        technical_score = (
            (1 - risk_metrics['technical_debt_score']) * 0.4 +
            community_metrics.get('code_quality_score', 0.5) * 0.3 +
            business_metrics.get('api_stability_score', 0.5) * 0.3
        )
        
        # 商业可行性得分
        business_score = (
            business_metrics['commercial_readiness'] * 0.4 +
            business_metrics['documentation_score'] * 0.3 +
            business_metrics['support_infrastructure_score'] * 0.3
        )
        
        return {
            'growth': min(growth_score, 1.0),
            'community': min(community_score, 1.0),
            'enterprise': min(enterprise_score, 1.0),
            'technical': min(technical_score, 1.0),
            'business': min(business_score, 1.0)
        }
    
    def _calculate_total_score(self, scores: Dict[str, float]) -> float:
        """计算加权总分"""
        total = sum(scores[key] * self.weights[key] for key in self.weights)
        
        # 转换为0-100分制
        total_score = total * 100
        
        # 应用非线性变换，使高分更加突出
        if total_score > 70:
            total_score = 70 + (total_score - 70) * 1.5
        
        return min(round(total_score, 2), 100)
    
    def _make_predictions(self, repo: Repository, scores: Dict, 
                         ross_metrics: Dict) -> Dict[str, any]:
        """进行预测分析"""
        # 基于历史数据的简单预测模型
        # 实际应用中应使用机器学习模型
        
        # 融资概率预测
        funding_factors = {
            'high_growth': ross_metrics['star_acceleration'] > 0.7,
            'strong_community': scores['community'] > 0.7,
            'enterprise_adoption': scores['enterprise'] > 0.5,
            'commercial_ready': scores['business'] > 0.6
        }
        
        funding_score = sum(1 for factor in funding_factors.values() if factor) / len(funding_factors)
        
        # 36-65%的高增长项目获得融资（根据描述）
        base_probability = 0.36
        if ross_metrics['relative_growth_rate'] > 2:  # 2倍增长
            base_probability = 0.65
        
        funding_probability = base_probability * funding_score
        
        # S曲线位置判断
        repo_age_months = (datetime.utcnow() - repo.created_at).days / 30
        if repo_age_months < 6 and repo.stars_count < 100:
            s_curve_position = "innovation"
        elif repo_age_months < 18 and repo.stars_count < 1000:
            s_curve_position = "early_adoption"
        elif ross_metrics['star_acceleration'] > 0.5:
            s_curve_position = "growth"
        else:
            s_curve_position = "maturity"
        
        return {
            'funding_probability_6m': round(funding_probability, 3),
            'funding_factors': funding_factors,
            's_curve_position': s_curve_position,
            'estimated_valuation_range': self._estimate_valuation(repo, scores),
            'growth_trajectory': self._predict_growth_trajectory(ross_metrics)
        }
    
    def _estimate_valuation(self, repo: Repository, scores: Dict) -> Dict[str, float]:
        """估算估值范围（仅供参考）"""
        # 基础估值因子
        base_value = repo.stars_count * 10000  # 每个star价值$10k（示例）
        
        # 调整因子
        multipliers = {
            'growth': 1 + scores['growth'] * 2,
            'enterprise': 1 + scores['enterprise'] * 1.5,
            'business': 1 + scores['business'] * 1.5
        }
        
        total_multiplier = np.prod(list(multipliers.values()))
        
        estimated_value = base_value * total_multiplier
        
        return {
            'low': round(estimated_value * 0.7, -5),  # 四舍五入到十万
            'mid': round(estimated_value, -5),
            'high': round(estimated_value * 1.5, -5),
            'confidence': 'low'  # 估值置信度
        }
    
    def _predict_growth_trajectory(self, ross_metrics: Dict) -> str:
        """预测增长轨迹"""
        if ross_metrics['star_acceleration'] > 0.8:
            return "exponential"
        elif ross_metrics['star_acceleration'] > 0.5:
            return "accelerating"
        elif ross_metrics['star_acceleration'] > 0.2:
            return "steady"
        else:
            return "slowing"
    
    def _generate_recommendations(self, repo: Repository, scores: Dict,
                                risk_metrics: Dict) -> List[Dict[str, str]]:
        """生成投资建议"""
        recommendations = []
        
        # 基于得分的建议
        if scores['total'] > 80:
            recommendations.append({
                'type': 'strong_buy',
                'priority': 'high',
                'message': '强烈建议投资：项目展现出卓越的增长潜力和市场采用度',
                'action': '立即进行深度尽职调查，考虑领投或大额投资'
            })
        elif scores['total'] > 65:
            recommendations.append({
                'type': 'buy',
                'priority': 'medium',
                'message': '建议投资：项目具有良好的发展前景',
                'action': '进行标准尽职调查，考虑参与投资'
            })
        elif scores['total'] > 50:
            recommendations.append({
                'type': 'watch',
                'priority': 'low',
                'message': '持续关注：项目有潜力但需要更多验证',
                'action': '加入观察列表，等待更多增长信号'
            })
        
        # 基于风险的建议
        if risk_metrics['bus_factor'] < 3:
            recommendations.append({
                'type': 'risk_warning',
                'priority': 'high',
                'message': '关键人员风险：项目过度依赖少数贡献者',
                'action': '评估团队扩展计划和知识传承机制'
            })
        
        if risk_metrics['star_inflation_risk'] > 0.7:
            recommendations.append({
                'type': 'risk_warning',
                'priority': 'medium',
                'message': '增长真实性存疑：检测到可能的虚假增长信号',
                'action': '深入分析用户质量和使用情况'
            })
        
        # 基于商业化的建议
        if scores['business'] < 0.5:
            recommendations.append({
                'type': 'improvement',
                'priority': 'medium',
                'message': '商业化准备不足：需要加强商业基础设施',
                'action': '与团队讨论商业化路线图和时间表'
            })
        
        # 时机建议
        if ross_metrics['star_acceleration'] > 0.8 and repo.stars_count < 5000:
            recommendations.append({
                'type': 'timing',
                'priority': 'high',
                'message': '最佳投资时机：项目处于高速增长早期阶段',
                'action': '优先处理，争取在下一轮融资前进入'
            })
        
        return recommendations