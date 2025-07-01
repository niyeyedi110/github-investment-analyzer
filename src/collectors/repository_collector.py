"""
仓库数据收集器
"""
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime
from sqlalchemy.orm import Session
from ..api.github_client import GitHubAPIClient
from ..models.database_models import Repository, Contributor, RepositoryContributor, StarHistory, Commit
from ..config.settings import settings
import structlog

logger = structlog.get_logger()

class RepositoryCollector:
    """仓库数据收集器"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
        self.github_client = GitHubAPIClient(settings.github_token)
    
    async def collect_repository(self, owner: str, repo: str) -> str:
        """
        收集仓库完整数据
        
        Returns:
            仓库ID
        """
        async with self.github_client as client:
            logger.info(f"Collecting repository data", owner=owner, repo=repo)
            
            # 获取仓库基本信息
            repo_data = await client.get_repository_stats(owner, repo)
            
            # 保存或更新仓库
            repository = self._save_repository(owner, repo, repo_data)
            
            # 并行收集详细数据
            tasks = [
                self._collect_contributors(repository, repo_data.get("contributors", [])),
                self._collect_star_history(repository, owner, repo),
                self._collect_recent_commits(repository, owner, repo)
            ]
            
            await asyncio.gather(*tasks)
            
            # 更新分析时间
            repository.last_analyzed_at = datetime.utcnow()
            repository.analysis_version = "1.0"
            self.db.commit()
            
            logger.info(f"Repository collection completed", 
                       repository_id=str(repository.id),
                       stars=repository.stars_count)
            
            return str(repository.id)
    
    def _save_repository(self, owner: str, repo: str, data: Dict[str, Any]) -> Repository:
        """保存或更新仓库信息"""
        basic_info = data.get("basic_info", {})
        
        # 查找现有仓库
        repository = self.db.query(Repository).filter_by(
            full_name=f"{owner}/{repo}"
        ).first()
        
        if not repository:
            repository = Repository(
                full_name=f"{owner}/{repo}",
                name=repo,
                owner=owner
            )
            self.db.add(repository)
        
        # 更新信息
        repository.github_id = basic_info.get("github_id", 0)
        repository.description = basic_info.get("description")
        repository.stars_count = basic_info.get("stars", 0)
        repository.forks_count = basic_info.get("forks", 0)
        repository.watchers_count = basic_info.get("watchers", 0)
        repository.open_issues_count = basic_info.get("open_issues", 0)
        repository.language = basic_info.get("language")
        repository.license = basic_info.get("license")
        repository.topics = basic_info.get("topics", [])
        
        # 解析时间
        if basic_info.get("created_at"):
            repository.created_at = datetime.fromisoformat(
                basic_info["created_at"].replace("Z", "+00:00")
            )
        if basic_info.get("updated_at"):
            repository.updated_at = datetime.fromisoformat(
                basic_info["updated_at"].replace("Z", "+00:00")
            )
        
        self.db.commit()
        return repository
    
    async def _collect_contributors(self, repository: Repository, 
                                  contributors_data: List[Dict[str, Any]]):
        """收集贡献者信息"""
        for contrib_data in contributors_data:
            # 查找或创建贡献者
            contributor = self.db.query(Contributor).filter_by(
                login=contrib_data["login"]
            ).first()
            
            if not contributor:
                contributor = Contributor(
                    login=contrib_data["login"],
                    github_id=contrib_data.get("github_id", 0)
                )
                self.db.add(contributor)
            
            # 更新贡献者信息
            contributor.company = contrib_data.get("company")
            contributor.email = contrib_data.get("email")
            contributor.followers_count = contrib_data.get("followers", 0)
            contributor.public_repos_count = contrib_data.get("public_repos", 0)
            
            # 创建仓库-贡献者关联
            repo_contrib = self.db.query(RepositoryContributor).filter_by(
                repository_id=repository.id,
                contributor_id=contributor.id
            ).first()
            
            if not repo_contrib:
                repo_contrib = RepositoryContributor(
                    repository_id=repository.id,
                    contributor_id=contributor.id
                )
                self.db.add(repo_contrib)
            
            repo_contrib.contributions_count = contrib_data.get("contributions", 0)
            
            # 标记核心贡献者
            if repo_contrib.contributions_count >= 10:
                repo_contrib.is_core_contributor = True
        
        self.db.commit()
    
    async def _collect_star_history(self, repository: Repository, owner: str, repo: str):
        """收集星标历史"""
        async with self.github_client as client:
            stargazers = await client.get_stargazers_with_dates(owner, repo, limit=500)
            
            for star_data in stargazers:
                # 检查是否已存在
                existing = self.db.query(StarHistory).filter_by(
                    repository_id=repository.id,
                    user_login=star_data["user"],
                    starred_at=datetime.fromisoformat(
                        star_data["starred_at"].replace("Z", "+00:00")
                    )
                ).first()
                
                if not existing:
                    star_history = StarHistory(
                        repository_id=repository.id,
                        user_login=star_data["user"],
                        starred_at=datetime.fromisoformat(
                            star_data["starred_at"].replace("Z", "+00:00")
                        ),
                        user_type=star_data.get("user_type"),
                        user_followers=star_data.get("user_followers")
                    )
                    self.db.add(star_history)
            
            self.db.commit()
    
    async def _collect_recent_commits(self, repository: Repository, owner: str, repo: str):
        """收集最近的提交记录"""
        # 这里简化实现，实际应该通过API获取
        logger.info(f"Collecting commits for {owner}/{repo}")
        # 实际实现需要调用GitHub API获取提交历史
    
    async def discover_repositories_by_domain(self, domain: str, limit: int = 100) -> List[str]:
        """
        通过域名发现仓库
        
        Returns:
            仓库列表 (owner/repo格式)
        """
        async with self.github_client as client:
            repos = await client.search_repositories_by_domain(domain, limit)
            
            repo_names = []
            for repo_data in repos:
                full_name = repo_data["full_name"]
                repo_names.append(full_name)
                
                # 保存发现的仓库
                owner, name = full_name.split("/")
                await self.collect_repository(owner, name)
            
            return repo_names
    
    async def batch_collect(self, repositories: List[str]) -> Dict[str, Any]:
        """批量收集多个仓库"""
        results = {
            "successful": [],
            "failed": []
        }
        
        tasks = []
        for repo_full_name in repositories:
            try:
                owner, repo = repo_full_name.split("/")
                task = self.collect_repository(owner, repo)
                tasks.append(task)
            except ValueError:
                results["failed"].append({
                    "repository": repo_full_name,
                    "error": "Invalid repository format"
                })
        
        # 并行执行
        task_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, result in enumerate(task_results):
            if isinstance(result, Exception):
                results["failed"].append({
                    "repository": repositories[i],
                    "error": str(result)
                })
            else:
                results["successful"].append({
                    "repository": repositories[i],
                    "id": result
                })
        
        return results