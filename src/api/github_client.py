"""
GitHub API客户端 - 支持REST和GraphQL
实现智能速率限制和认证管理
"""
import asyncio
import time
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timezone
import httpx
try:
    from github import Github, GithubException
except ImportError:  # pragma: no cover - 用于离线演示环境
    Github = None
    GithubException = Exception

try:
    from gql import gql, Client
    from gql.transport.httpx import HTTPXAsyncTransport
except ImportError:  # pragma: no cover - 用于离线演示环境
    gql = None
    Client = None
    HTTPXAsyncTransport = None

import structlog
from tenacity import retry, stop_after_attempt, wait_exponential
from pyrate_limiter import Duration, Limiter, BucketFullException

logger = structlog.get_logger()

class GitHubAPIClient:
    """GitHub API客户端，支持REST和GraphQL"""
    
    def __init__(self, access_token: str, app_id: Optional[str] = None, 
                 app_private_key: Optional[str] = None):
        if Github is None or Client is None:
            raise RuntimeError(
                "GitHub client dependencies are not installed. Please install PyGithub and gql "
                "or enable OFFLINE_MODE."
            )

        self.access_token = access_token
        self.app_id = app_id
        self.app_private_key = app_private_key

        # REST API客户端
        self.rest_client = Github(access_token)

        # GraphQL客户端
        transport = HTTPXAsyncTransport(
            url="https://api.github.com/graphql",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        self.graphql_client = Client(transport=transport, fetch_schema_from_transport=True)
        
        # 速率限制器 - GitHub Apps有更高限制
        if app_id:
            # GitHub Apps: 15,000 requests/hour
            self.rate_limiter = Limiter(
                Duration.HOUR * 1,  
                capacity=15000,
                raise_when_full=False
            )
        else:
            # Personal token: 5,000 requests/hour
            self.rate_limiter = Limiter(
                Duration.HOUR * 1,
                capacity=5000,
                raise_when_full=False
            )
        
        # 请求客户端，支持ETag
        self.http_client = httpx.AsyncClient(
            headers={"Authorization": f"token {access_token}"},
            timeout=30.0
        )
        self.etag_cache = {}
        
    async def __aenter__(self):
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.http_client.aclose()
    
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=4, max=10))
    async def _make_request(self, url: str, method: str = "GET", 
                          use_etag: bool = True, **kwargs) -> httpx.Response:
        """发起HTTP请求，支持ETag和重试"""
        try:
            # 检查速率限制
            self.rate_limiter.try_acquire()
            
            # 添加ETag支持
            if use_etag and url in self.etag_cache and method == "GET":
                kwargs.setdefault("headers", {})["If-None-Match"] = self.etag_cache[url]
            
            response = await self.http_client.request(method, url, **kwargs)
            
            # 更新ETag缓存
            if "ETag" in response.headers:
                self.etag_cache[url] = response.headers["ETag"]
            
            # 检查速率限制响应头
            self._update_rate_limit(response.headers)
            
            response.raise_for_status()
            return response
            
        except BucketFullException:
            logger.warning("Rate limit reached, waiting...")
            await asyncio.sleep(60)  # 等待1分钟
            return await self._make_request(url, method, use_etag, **kwargs)
    
    def _update_rate_limit(self, headers: Dict[str, str]):
        """更新速率限制信息"""
        remaining = headers.get("X-RateLimit-Remaining")
        reset_time = headers.get("X-RateLimit-Reset")
        
        if remaining and reset_time:
            logger.debug(f"Rate limit remaining: {remaining}, reset at: {reset_time}")
    
    async def get_repository(self, owner: str, repo: str) -> Dict[str, Any]:
        """获取仓库详细信息"""
        url = f"https://api.github.com/repos/{owner}/{repo}"
        response = await self._make_request(url)
        
        if response.status_code == 304:  # Not Modified
            logger.debug(f"Repository {owner}/{repo} not modified")
            return None
            
        return response.json()
    
    async def get_repository_stats(self, owner: str, repo: str) -> Dict[str, Any]:
        """获取仓库统计信息"""
        repo_data = await self.get_repository(owner, repo)
        if not repo_data:
            return None
        
        # 并行获取额外统计
        tasks = [
            self.get_contributors(owner, repo),
            self.get_commit_activity(owner, repo),
            self.get_issues_stats(owner, repo),
            self.get_stargazers_with_dates(owner, repo, limit=100)
        ]
        
        contributors, commits, issues, stargazers = await asyncio.gather(*tasks)
        
        return {
            "basic_info": {
                "name": repo_data["name"],
                "full_name": repo_data["full_name"],
                "description": repo_data["description"],
                "created_at": repo_data["created_at"],
                "updated_at": repo_data["updated_at"],
                "stars": repo_data["stargazers_count"],
                "forks": repo_data["forks_count"],
                "watchers": repo_data["watchers_count"],
                "open_issues": repo_data["open_issues_count"],
                "language": repo_data["language"],
                "license": repo_data["license"]["name"] if repo_data.get("license") else None,
                "topics": repo_data.get("topics", [])
            },
            "contributors": contributors,
            "commit_activity": commits,
            "issues_stats": issues,
            "recent_stargazers": stargazers
        }
    
    async def get_contributors(self, owner: str, repo: str, limit: int = 100) -> List[Dict[str, Any]]:
        """获取贡献者列表"""
        url = f"https://api.github.com/repos/{owner}/{repo}/contributors"
        response = await self._make_request(url, params={"per_page": limit})
        
        if response.status_code == 304:
            return []
            
        contributors = response.json()
        
        # 获取贡献者详细信息
        detailed_contributors = []
        for contributor in contributors[:30]:  # 限制详细查询数量
            user_data = await self.get_user_details(contributor["login"])
            detailed_contributors.append({
                "login": contributor["login"],
                "contributions": contributor["contributions"],
                "avatar_url": contributor["avatar_url"],
                "company": user_data.get("company"),
                "email": user_data.get("email"),
                "followers": user_data.get("followers"),
                "public_repos": user_data.get("public_repos")
            })
        
        return detailed_contributors
    
    async def get_user_details(self, username: str) -> Dict[str, Any]:
        """获取用户详细信息"""
        url = f"https://api.github.com/users/{username}"
        response = await self._make_request(url)
        return response.json() if response.status_code != 304 else {}
    
    async def get_commit_activity(self, owner: str, repo: str) -> Dict[str, Any]:
        """获取提交活动统计"""
        url = f"https://api.github.com/repos/{owner}/{repo}/stats/commit_activity"
        response = await self._make_request(url)
        
        if response.status_code == 304:
            return {}
            
        weekly_data = response.json()
        
        # 计算统计信息
        total_commits = sum(week["total"] for week in weekly_data)
        recent_commits = sum(week["total"] for week in weekly_data[-4:])  # 最近4周
        
        return {
            "total_commits_year": total_commits,
            "recent_commits_month": recent_commits,
            "weekly_data": weekly_data[-12:]  # 最近12周数据
        }
    
    async def get_issues_stats(self, owner: str, repo: str) -> Dict[str, Any]:
        """获取问题统计"""
        # 获取最近关闭的问题
        closed_url = f"https://api.github.com/repos/{owner}/{repo}/issues"
        closed_response = await self._make_request(
            closed_url, 
            params={"state": "closed", "per_page": 30, "sort": "updated"}
        )
        
        if closed_response.status_code == 304:
            return {}
        
        closed_issues = closed_response.json()
        
        # 计算解决时间
        resolution_times = []
        for issue in closed_issues:
            if issue.get("pull_request"):  # 跳过PR
                continue
            created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
            closed = datetime.fromisoformat(issue["closed_at"].replace("Z", "+00:00"))
            resolution_times.append((closed - created).total_seconds() / 3600)  # 小时
        
        avg_resolution_time = sum(resolution_times) / len(resolution_times) if resolution_times else 0
        
        return {
            "avg_resolution_hours": avg_resolution_time,
            "closed_issues_count": len(closed_issues),
            "median_resolution_hours": sorted(resolution_times)[len(resolution_times)//2] if resolution_times else 0
        }
    
    async def get_stargazers_with_dates(self, owner: str, repo: str, limit: int = 100) -> List[Dict[str, Any]]:
        """获取星标用户及时间（需要特殊Accept header）"""
        url = f"https://api.github.com/repos/{owner}/{repo}/stargazers"
        response = await self._make_request(
            url,
            headers={"Accept": "application/vnd.github.star+json"},
            params={"per_page": limit}
        )
        
        if response.status_code == 304:
            return []
            
        stargazers = response.json()
        
        # 分析星标用户
        analyzed_stargazers = []
        for star_event in stargazers[:50]:  # 限制分析数量
            user = star_event["user"]
            analyzed_stargazers.append({
                "user": user["login"],
                "starred_at": star_event["starred_at"],
                "user_type": user["type"],
                "user_followers": user.get("followers", 0)
            })
        
        return analyzed_stargazers
    
    async def search_repositories_by_domain(self, domain: str, limit: int = 100) -> List[Dict[str, Any]]:
        """通过域名搜索仓库（在提交信息中）"""
        query = f"@{domain} in:commit"
        url = "https://api.github.com/search/repositories"
        
        all_repos = []
        page = 1
        
        while len(all_repos) < limit:
            response = await self._make_request(
                url,
                params={
                    "q": query,
                    "sort": "updated",
                    "per_page": min(100, limit - len(all_repos)),
                    "page": page
                }
            )
            
            data = response.json()
            repos = data.get("items", [])
            
            if not repos:
                break
                
            all_repos.extend(repos)
            page += 1
            
            # 检查是否还有更多结果
            if len(repos) < 100 or len(all_repos) >= data.get("total_count", 0):
                break
        
        return all_repos[:limit]
    
    async def get_repository_dependencies(self, owner: str, repo: str) -> Dict[str, List[str]]:
        """分析仓库依赖（通过文件内容）"""
        dependencies = {
            "python": [],
            "javascript": [],
            "ruby": [],
            "go": []
        }
        
        # 检查各种依赖文件
        dependency_files = {
            "requirements.txt": "python",
            "setup.py": "python",
            "package.json": "javascript",
            "Gemfile": "ruby",
            "go.mod": "go"
        }
        
        for filename, lang in dependency_files.items():
            try:
                url = f"https://api.github.com/repos/{owner}/{repo}/contents/{filename}"
                response = await self._make_request(url)
                
                if response.status_code == 200:
                    content = response.json()
                    # 这里可以进一步解析内容提取依赖
                    dependencies[lang].append(filename)
            except Exception as e:
                logger.debug(f"Could not fetch {filename}: {e}")
        
        return dependencies
    
    async def execute_graphql_query(self, query: str, variables: Optional[Dict] = None) -> Dict[str, Any]:
        """执行GraphQL查询"""
        try:
            self.rate_limiter.try_acquire()
            result = await self.graphql_client.execute_async(gql(query), variable_values=variables)
            return result
        except Exception as e:
            logger.error(f"GraphQL query failed: {e}")
            raise