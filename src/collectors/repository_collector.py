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
        self.offline_mode = settings.offline_mode
        self.github_client = None if self.offline_mode else GitHubAPIClient(settings.github_token)

    async def collect_repository(self, owner: str, repo: str) -> str:
        """
        收集仓库完整数据

        Returns:
            仓库ID
        """
        logger.info("Collecting repository data", owner=owner, repo=repo)

        if self.offline_mode:
            repo_data = self._generate_mock_repository(owner, repo)
        else:
            async with self.github_client as client:
                repo_data = await client.get_repository_stats(owner, repo)

        if not repo_data:
            raise ValueError("Unable to retrieve repository data")

        repository = self._save_repository(owner, repo, repo_data)

        if self.offline_mode:
            await self._collect_mock_details(repository, repo_data)
        else:
            tasks = [
                self._collect_contributors(repository, repo_data.get("contributors", [])),
                self._collect_star_history(repository, owner, repo),
                self._collect_recent_commits(repository, owner, repo)
            ]
            await asyncio.gather(*tasks)

        repository.last_analyzed_at = datetime.utcnow()
        repository.analysis_version = "1.0"
        self.db.commit()

        logger.info(
            "Repository collection completed",
            repository_id=str(repository.id),
            stars=repository.stars_count,
        )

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

    async def _collect_mock_details(self, repository: Repository, data: Dict[str, Any]):
        """离线模式下保存模拟数据"""
        await self._collect_contributors(repository, data.get("contributors", []))
        self._save_mock_star_history(repository, data.get("recent_stargazers", []))
        self._save_mock_commits(repository, data.get("recent_commits", []))

    def _save_mock_star_history(self, repository: Repository, stargazers: List[Dict[str, Any]]):
        for star_data in stargazers:
            starred_at = datetime.fromisoformat(star_data["starred_at"].replace("Z", "+00:00"))
            existing = self.db.query(StarHistory).filter_by(
                repository_id=repository.id,
                user_login=star_data["user"],
                starred_at=starred_at
            ).first()

            if not existing:
                star_history = StarHistory(
                    repository_id=repository.id,
                    user_login=star_data["user"],
                    starred_at=starred_at,
                    user_type=star_data.get("user_type"),
                    user_followers=star_data.get("user_followers")
                )
                self.db.add(star_history)

        self.db.commit()

    def _save_mock_commits(self, repository: Repository, commits: List[Dict[str, Any]]):
        for commit_data in commits:
            committed_at = datetime.fromisoformat(commit_data["committed_at"].replace("Z", "+00:00"))
            existing = self.db.query(Commit).filter_by(sha=commit_data["sha"]).first()

            if existing:
                continue

            commit = Commit(
                sha=commit_data["sha"],
                repository_id=repository.id,
                committed_at=committed_at,
                message=commit_data.get("message"),
                additions=commit_data.get("additions", 0),
                deletions=commit_data.get("deletions", 0),
                files_changed=commit_data.get("files_changed", 0)
            )
            self.db.add(commit)

        self.db.commit()

    def _generate_mock_repository(self, owner: str, repo: str) -> Dict[str, Any]:
        """生成模拟仓库数据，方便在终端快速体验"""
        now = datetime.utcnow()
        mock_id = abs(hash(f"{owner}/{repo}")) % 1_000_000_000

        return {
            "basic_info": {
                "name": repo,
                "full_name": f"{owner}/{repo}",
                "description": "Mock repository data for offline mode",
                "created_at": (now.replace(year=max(2008, now.year - 3))).isoformat() + "Z",
                "updated_at": now.isoformat() + "Z",
                "stars": 4200,
                "forks": 320,
                "watchers": 500,
                "open_issues": 42,
                "language": "Python",
                "license": "MIT",
                "topics": ["investment", "analysis", "demo"],
                "github_id": mock_id,
            },
            "contributors": [
                {
                    "login": f"{owner}_lead",
                    "contributions": 120,
                    "avatar_url": "https://example.com/avatar.png",
                    "company": f"{owner.title()} Labs",
                    "email": f"lead@{owner}.example.com",
                    "followers": 1500,
                    "public_repos": 35,
                    "github_id": mock_id + 1
                },
                {
                    "login": f"{repo}_maintainer",
                    "contributions": 85,
                    "avatar_url": "https://example.com/avatar2.png",
                    "company": "Community",
                    "email": None,
                    "followers": 640,
                    "public_repos": 18,
                    "github_id": mock_id + 2
                }
            ],
            "recent_stargazers": [
                {
                    "user": "investor_bot",
                    "user_type": "User",
                    "starred_at": now.isoformat() + "Z",
                    "user_followers": 250
                },
                {
                    "user": "tech_observer",
                    "user_type": "User",
                    "starred_at": (now.replace(day=max(1, now.day - 3))).isoformat() + "Z",
                    "user_followers": 120
                }
            ],
            "recent_commits": [
                {
                    "sha": f"mock{mock_id:08x}",
                    "message": "Improve offline analytics pipeline",
                    "committed_at": now.isoformat() + "Z",
                    "additions": 240,
                    "deletions": 35,
                    "files_changed": 12
                }
            ]
        }
    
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