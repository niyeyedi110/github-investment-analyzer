"""
主应用入口
"""
import asyncio
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from prometheus_client import make_asgi_app
import structlog
from .api.routes import api_router
from .database.connection import init_db
from .config.settings import settings
from .utils.logger import setup_logging

# 设置日志
setup_logging()
logger = structlog.get_logger()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    logger.info("Starting GitHub Investment Analyzer", version=settings.app_version)
    
    # 初始化数据库
    init_db()
    logger.info("Database initialized")
    
    # 启动后台任务
    if settings.scheduler_enabled:
        from .tasks.scheduler import start_scheduler
        scheduler = start_scheduler()
        logger.info("Scheduler started")
    
    yield
    
    # 关闭时
    logger.info("Shutting down GitHub Investment Analyzer")
    
    if settings.scheduler_enabled and 'scheduler' in locals():
        scheduler.shutdown()
        logger.info("Scheduler stopped")

# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Automated GitHub-based startup investment analysis platform",
    lifespan=lifespan
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 添加API路由
app.include_router(api_router, prefix=settings.api_prefix)

# 添加Prometheus metrics endpoint
if settings.metrics_enabled:
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

# 健康检查端点
@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "version": settings.app_version,
        "service": settings.app_name
    }

# 根路径
@app.get("/")
async def root():
    """根路径"""
    return {
        "message": "GitHub Investment Analyzer API",
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health"
    }

def run():
    """运行应用"""
    uvicorn.run(
        "src.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )

if __name__ == "__main__":
    run()