"""
商业可行性分析模块
"""
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
from sqlalchemy.orm import Session
from ..models.database_models import Repository, Commit, Issue
from ..api.github_client import GitHubAPIClient
import structlog

logger = structlog.get_logger()

class BusinessViabilityAnalyzer:
    """商业可行性分析器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        
        # 商业化关键词
        self.commercial_keywords = {
            'pricing': ['pricing', 'price', 'cost', 'fee', 'subscription', 'plan', 'tier'],
            'enterprise': ['enterprise', 'business', 'corporate', 'professional', 'team'],
            'support': ['support', 'sla', 'service level', 'customer success', 'help'],
            'api': ['api', 'sdk', 'integration', 'webhook', 'rest', 'graphql'],
            'security': ['security', 'authentication', 'authorization', 'sso', 'saml', 'oauth'],
            'compliance': ['compliance', 'gdpr', 'hipaa', 'soc2', 'iso27001']
        }
        
        # 文档质量检查模式
        self.doc_patterns = {
            'api_docs': re.compile(r'(api[-_]?(docs?|documentation|reference))', re.I),
            'getting_started': re.compile(r'(getting[-_]?started|quick[-_]?start|tutorial)', re.I),
            'examples': re.compile(r'(examples?|samples?|demo)', re.I),
            'deployment': re.compile(r'(deploy(ment)?|installation|setup)', re.I),
            'architecture': re.compile(r'(architecture|design|overview)', re.I)
        }
    
    async def analyze_business_viability(self, repository_id: str) -> Dict[str, any]:
        """
        分析仓库的商业可行性
        
        Returns:
            包含商业可行性各项指标的字典
        """
        repo = self.db.query(Repository).filter_by(id=repository_id).first()
        if not repo:
            raise ValueError(f"Repository {repository_id} not found")
        
        # 并行分析各项指标
        doc_quality = self._analyze_documentation_quality(repo)
        license_evolution = self._analyze_license_evolution(repo)
        commercial_signals = await self._detect_commercial_signals(repo)
        support_infrastructure = self._analyze_support_infrastructure(repo)
        
        # 计算商业准备度
        commercial_readiness = self._calculate_commercial_readiness(
            doc_quality,
            license_evolution,
            commercial_signals,
            support_infrastructure
        )
        
        return {
            "commercial_readiness": commercial_readiness,
            "documentation_score": doc_quality["overall_score"],
            "license_status": license_evolution,
            "commercial_signals": commercial_signals,
            "support_infrastructure_score": support_infrastructure["score"],
            "monetization_potential": self._assess_monetization_potential(repo, commercial_signals),
            "enterprise_readiness": self._assess_enterprise_readiness(repo, doc_quality, support_infrastructure),
            "analyzed_at": datetime.utcnow().isoformat()
        }
    
    def _analyze_documentation_quality(self, repo: Repository) -> Dict[str, any]:
        """分析文档质量"""
        # 检查README内容
        # 注：实际实现需要通过GitHub API获取文件内容
        doc_scores = {
            'has_readme': 1.0,  # 假设都有README
            'api_documentation': 0,
            'getting_started': 0,
            'examples': 0,
            'deployment_guide': 0,
            'architecture_docs': 0
        }
        
        # 检查是否有专门的文档目录
        # 这里简化处理，实际需要通过API检查
        if repo.topics and any('documentation' in topic for topic in repo.topics):
            doc_scores['api_documentation'] = 0.8
        
        # 计算总体文档分数
        overall_score = sum(doc_scores.values()) / len(doc_scores)
        
        return {
            "overall_score": overall_score,
            "components": doc_scores,
            "has_dedicated_docs": overall_score > 0.5,
            "doc_completeness": self._get_doc_completeness_level(overall_score)
        }
    
    def _analyze_license_evolution(self, repo: Repository) -> Dict[str, any]:
        """分析许可证演变"""
        # 获取许可证变更历史
        # 简化实现，实际需要分析git历史
        current_license = repo.license or "None"
        
        license_info = {
            "current_license": current_license,
            "is_permissive": current_license in ['MIT', 'Apache-2.0', 'BSD-3-Clause'],
            "is_dual_license": False,  # 需要检查是否有多个许可证
            "has_cla": False,  # 需要检查是否有贡献者许可协议
            "commercial_friendly": current_license not in ['GPL-3.0', 'AGPL-3.0'],
            "license_changes": []  # 许可证变更历史
        }
        
        # 评估许可证对商业化的友好程度
        if license_info["is_permissive"]:
            license_info["commercialization_score"] = 1.0
        elif license_info["is_dual_license"]:
            license_info["commercialization_score"] = 0.8
        elif license_info["commercial_friendly"]:
            license_info["commercialization_score"] = 0.6
        else:
            license_info["commercialization_score"] = 0.2
        
        return license_info
    
    async def _detect_commercial_signals(self, repo: Repository) -> Dict[str, any]:
        """检测商业化信号"""
        signals = {
            'has_pricing_page': False,
            'has_enterprise_features': False,
            'has_support_channels': False,
            'has_api_documentation': False,
            'has_security_features': False,
            'commercial_keywords_count': 0,
            'signals_detected': []
        }
        
        # 分析最近的提交信息
        recent_commits = self.db.query(Commit).filter(
            Commit.repository_id == repo.id,
            Commit.committed_at > datetime.utcnow() - timedelta(days=180)
        ).limit(500).all()
        
        # 检查提交信息中的商业关键词
        for commit in recent_commits:
            if not commit.message:
                continue
                
            message_lower = commit.message.lower()
            for category, keywords in self.commercial_keywords.items():
                if any(keyword in message_lower for keyword in keywords):
                    signals['commercial_keywords_count'] += 1
                    signals['signals_detected'].append({
                        'type': category,
                        'commit': commit.sha[:7],
                        'date': commit.committed_at.isoformat()
                    })
                    
                    # 设置特定标志
                    if category == 'pricing':
                        signals['has_pricing_page'] = True
                    elif category == 'enterprise':
                        signals['has_enterprise_features'] = True
                    elif category == 'support':
                        signals['has_support_channels'] = True
                    elif category == 'api':
                        signals['has_api_documentation'] = True
                    elif category == 'security':
                        signals['has_security_features'] = True
        
        # 分析Issues中的商业讨论
        recent_issues = self.db.query(Issue).filter(
            Issue.repository_id == repo.id,
            Issue.created_at > datetime.utcnow() - timedelta(days=90)
        ).limit(100).all()
        
        enterprise_requests = 0
        for issue in recent_issues:
            if issue.title:
                title_lower = issue.title.lower()
                if any(keyword in title_lower for keyword in self.commercial_keywords['enterprise']):
                    enterprise_requests += 1
        
        signals['enterprise_interest_score'] = min(enterprise_requests / 10, 1.0)  # 10个企业相关issue满分
        
        return signals
    
    def _analyze_support_infrastructure(self, repo: Repository) -> Dict[str, any]:
        """分析支持基础设施"""
        infrastructure = {
            'has_issue_templates': False,
            'has_contributing_guide': False,
            'has_code_of_conduct': False,
            'has_security_policy': False,
            'response_time_grade': 'Unknown',
            'support_channels': []
        }
        
        # 检查项目配置文件（简化实现）
        if repo.topics:
            if 'support' in repo.topics:
                infrastructure['support_channels'].append('dedicated-support')
        
        # 计算基础设施成熟度分数
        maturity_points = 0
        if infrastructure['has_issue_templates']:
            maturity_points += 1
        if infrastructure['has_contributing_guide']:
            maturity_points += 1
        if infrastructure['has_code_of_conduct']:
            maturity_points += 1
        if infrastructure['has_security_policy']:
            maturity_points += 2  # 安全策略权重更高
        
        infrastructure['score'] = maturity_points / 5  # 满分5分
        infrastructure['maturity_level'] = self._get_maturity_level(infrastructure['score'])
        
        return infrastructure
    
    def _calculate_commercial_readiness(self, doc_quality: Dict, license_evolution: Dict,
                                      commercial_signals: Dict, support_infrastructure: Dict) -> float:
        """计算商业准备度综合分数"""
        # 各项权重
        weights = {
            'documentation': 0.25,
            'license': 0.20,
            'commercial_signals': 0.30,
            'support': 0.25
        }
        
        # 计算各项得分
        scores = {
            'documentation': doc_quality['overall_score'],
            'license': license_evolution.get('commercialization_score', 0.5),
            'commercial_signals': min(commercial_signals['commercial_keywords_count'] / 50, 1.0),
            'support': support_infrastructure['score']
        }
        
        # 加权总分
        readiness_score = sum(scores[key] * weights[key] for key in weights)
        
        # 如果有明确的商业化信号，给予加分
        if commercial_signals['has_pricing_page']:
            readiness_score = min(readiness_score * 1.2, 1.0)
        
        return round(readiness_score, 3)
    
    def _assess_monetization_potential(self, repo: Repository, commercial_signals: Dict) -> Dict[str, any]:
        """评估货币化潜力"""
        potential = {
            'recommended_model': [],
            'estimated_difficulty': 'Medium',
            'key_strengths': [],
            'key_challenges': []
        }
        
        # 基于项目特征推荐商业模式
        if commercial_signals['has_api_documentation']:
            potential['recommended_model'].append('API as a Service')
            potential['key_strengths'].append('Well-documented API')
        
        if commercial_signals['has_enterprise_features']:
            potential['recommended_model'].append('Enterprise Licensing')
            potential['key_strengths'].append('Enterprise-ready features')
        
        if repo.stars_count > 5000:
            potential['recommended_model'].append('Open Core Model')
            potential['key_strengths'].append('Large community adoption')
        
        # 评估挑战
        if not commercial_signals['has_support_channels']:
            potential['key_challenges'].append('Need to establish support infrastructure')
        
        if repo.license == 'GPL-3.0':
            potential['key_challenges'].append('License may limit commercial options')
            potential['estimated_difficulty'] = 'High'
        
        return potential
    
    def _assess_enterprise_readiness(self, repo: Repository, doc_quality: Dict, 
                                   support_infrastructure: Dict) -> Dict[str, any]:
        """评估企业级准备度"""
        readiness = {
            'score': 0,
            'missing_components': [],
            'strengths': [],
            'recommendations': []
        }
        
        # 检查必要组件
        if doc_quality['overall_score'] < 0.7:
            readiness['missing_components'].append('Comprehensive documentation')
            readiness['recommendations'].append('Improve API and deployment documentation')
        
        if support_infrastructure['score'] < 0.6:
            readiness['missing_components'].append('Mature support infrastructure')
            readiness['recommendations'].append('Implement SLA and dedicated support channels')
        
        # 计算准备度分数
        readiness['score'] = (doc_quality['overall_score'] + support_infrastructure['score']) / 2
        
        # 评级
        if readiness['score'] >= 0.8:
            readiness['grade'] = 'Enterprise-Ready'
        elif readiness['score'] >= 0.6:
            readiness['grade'] = 'Nearly Ready'
        elif readiness['score'] >= 0.4:
            readiness['grade'] = 'Significant Gaps'
        else:
            readiness['grade'] = 'Not Ready'
        
        return readiness
    
    def _get_doc_completeness_level(self, score: float) -> str:
        """获取文档完整性级别"""
        if score >= 0.8:
            return "Comprehensive"
        elif score >= 0.6:
            return "Good"
        elif score >= 0.4:
            return "Basic"
        elif score >= 0.2:
            return "Minimal"
        else:
            return "Insufficient"
    
    def _get_maturity_level(self, score: float) -> str:
        """获取成熟度级别"""
        if score >= 0.8:
            return "Mature"
        elif score >= 0.6:
            return "Developing"
        elif score >= 0.4:
            return "Early Stage"
        else:
            return "Nascent"