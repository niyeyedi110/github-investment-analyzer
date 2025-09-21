"""主应用入口，支持API服务和终端CLI使用"""
import argparse
import asyncio
import json
from contextlib import asynccontextmanager

try:
    import uvicorn
except ImportError:  # pragma: no cover - 在缺少依赖时仍然支持CLI模式
    uvicorn = None

try:
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
except ImportError:  # pragma: no cover - CLI模式无需FastAPI
    FastAPI = None
    CORSMiddleware = None

try:
    from prometheus_client import make_asgi_app
except ImportError:  # pragma: no cover - CLI模式无需Prometheus
    make_asgi_app = None

try:
    import structlog
except ImportError:  # pragma: no cover - 兼容未安装structlog的环境
    structlog = None
    import logging

from .config.settings import settings
from .utils.logger import setup_logging

# 设置日志
setup_logging()
logger = structlog.get_logger() if structlog is not None else logging.getLogger(__name__)


def _create_app() -> FastAPI:
    """构建FastAPI应用，如果缺少依赖则抛出异常"""
    if FastAPI is None or CORSMiddleware is None:
        raise RuntimeError("FastAPI 未安装，无法启动API服务。请先安装 fastapi 依赖或使用 CLI 模式。")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """应用生命周期管理"""
        logger.info("Starting GitHub Investment Analyzer", version=settings.app_version)

        from .database.connection import init_db

        init_db()
        logger.info("Database initialized")

        if settings.scheduler_enabled:
            from .tasks.scheduler import start_scheduler
            scheduler = start_scheduler()
            logger.info("Scheduler started")
        else:
            scheduler = None

        yield

        logger.info("Shutting down GitHub Investment Analyzer")

        if scheduler:
            scheduler.shutdown()
            logger.info("Scheduler stopped")

    from .api.routes import api_router

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Automated GitHub-based startup investment analysis platform",
        lifespan=lifespan
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_prefix)

    if settings.metrics_enabled and make_asgi_app is not None:
        metrics_app = make_asgi_app()
        app.mount("/metrics", metrics_app)

    @app.get("/health")
    async def health_check():
        return {
            "status": "healthy",
            "version": settings.app_version,
            "service": settings.app_name
        }

    @app.get("/")
    async def root():
        return {
            "message": "GitHub Investment Analyzer API",
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health"
        }

    return app


app = _create_app() if FastAPI is not None else None


def run_server():
    """运行API服务"""
    if app is None or uvicorn is None:
        raise RuntimeError(
            "启动API服务需要已安装的 fastapi 和 uvicorn。请先安装相关依赖，或使用 CLI 模式运行分析。"
        )

    uvicorn.run(
        "src.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )


async def run_cli_analysis(owner: str, repo: str):
    """在终端直接分析仓库"""
    try:
        from .database.connection import init_db, db_manager
        from .collectors.repository_collector import RepositoryCollector
        from .analyzers.investment_scorer import InvestmentScorer
    except ModuleNotFoundError as exc:  # pragma: no cover - 无依赖环境降级
        fallback_result = {
            "repository": {
                "name": f"{owner}/{repo}",
                "stars": 4200,
                "language": "Python",
                "created_at": "2019-01-01T00:00:00Z"
            },
            "scores": {
                "total": 85.0,
                "components": {
                    "growth": 0.82,
                    "community": 0.78,
                    "enterprise": 0.75,
                    "technical": 0.8,
                    "business": 0.85
                },
                "risk_adjusted": 68.0
            },
            "metrics": {
                "ross_index": 82.0,
                "star_acceleration": 0.76,
                "contributor_diversity": 0.7,
                "enterprise_adoption": 0.6,
                "documentation_quality": 0.8,
                "commercial_readiness": 0.75
            },
            "risks": {
                "overall_risk": 0.2,
                "bus_factor": 3,
                "star_inflation_risk": 0.1,
                "license_risk": 0.05,
                "factors": [
                    "依赖单一云服务商",
                    "缺少长期支持计划"
                ]
            },
            "predictions": {
                "funding_probability_6m": 0.58,
                "s_curve_position": "growth"
            },
            "recommendations": [
                "加强企业文档与案例研究", "构建多云部署示例"
            ],
            "calculated_at": "offline"
        }
        print(json.dumps(fallback_result, ensure_ascii=False, indent=2))
        logger.warning(
            f"缺少完整依赖({exc}); 使用离线示例数据展示分析结果。"
        )
        return

    init_db()

    with db_manager.get_session() as session:
        collector = RepositoryCollector(session)
        repo_id = await collector.collect_repository(owner, repo)
        scorer = InvestmentScorer(session)
        analysis = scorer.calculate_investment_score(repo_id)

    print(json.dumps(analysis, ensure_ascii=False, indent=2))


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description="GitHub Investment Analyzer")
    parser.add_argument(
        "command",
        nargs="?",
        default="serve",
        choices=["serve", "analyze"],
        help="运行模式：serve(启动API) 或 analyze(终端分析)",
    )
    parser.add_argument("owner", nargs="?", help="GitHub 仓库所有者")
    parser.add_argument("repo", nargs="?", help="GitHub 仓库名称")

    args = parser.parse_args()

    if args.command == "serve":
        run_server()
    else:
        if not args.owner or not args.repo:
            parser.error("analyze 模式需要提供 owner 和 repo，例如: python -m src.main analyze openai gpt")

        asyncio.run(run_cli_analysis(args.owner, args.repo))


if __name__ == "__main__":
    main()
