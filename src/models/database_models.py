"""数据库模型定义"""
from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    JSON,
    ForeignKey,
    Index,
    Text,
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.types import TypeDecorator, CHAR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
import uuid

Base = declarative_base()


class GUID(TypeDecorator):
    """平台无关的UUID类型，兼容SQLite和PostgreSQL"""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(uuid.UUID(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        return uuid.UUID(value)


class Company(Base):
    """公司信息表"""

    __tablename__ = "companies"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False, unique=True)
    domain = Column(String(255), index=True)
    industry = Column(String(100))
    size = Column(String(50))  # startup, small, medium, large, enterprise
    is_fortune_500 = Column(Boolean, default=False)
    is_fortune_100 = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    employees = relationship("CompanyEmployee", back_populates="company")
    repositories = relationship("Repository", back_populates="company")


class Repository(Base):
    """仓库信息表"""

    __tablename__ = "repositories"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    github_id = Column(Integer, nullable=True)
    full_name = Column(String(255), unique=True, nullable=False)  # owner/repo
    name = Column(String(255), nullable=False)
    owner = Column(String(255), nullable=False)
    description = Column(Text)

    # 基础指标
    stars_count = Column(Integer, default=0)
    forks_count = Column(Integer, default=0)
    watchers_count = Column(Integer, default=0)
    open_issues_count = Column(Integer, default=0)

    # 元数据
    language = Column(String(50))
    license = Column(String(100))
    topics = Column(JSON)  # 标签列表
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    pushed_at = Column(DateTime)

    # 公司关联
    company_id = Column(GUID(), ForeignKey("companies.id"))
    is_official = Column(Boolean, default=False)  # 是否官方仓库

    # 分析元数据
    last_analyzed_at = Column(DateTime)
    analysis_version = Column(String(20))  # 分析算法版本

    created_at_db = Column(DateTime, default=datetime.utcnow)
    updated_at_db = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    company = relationship("Company", back_populates="repositories")
    metrics = relationship("RepositoryMetrics", back_populates="repository")
    contributors = relationship(
        "Contributor",
        secondary="repository_contributors",
        back_populates="repositories",
    )
    star_history = relationship("StarHistory", back_populates="repository")

    # 索引
    __table_args__ = (
        Index("idx_repo_stars", "stars_count"),
        Index("idx_repo_language", "language"),
        Index("idx_repo_updated", "updated_at"),
    )


class Contributor(Base):
    """贡献者信息表"""

    __tablename__ = "contributors"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    github_id = Column(Integer, nullable=True)
    login = Column(String(255), unique=True, nullable=False)
    name = Column(String(255))
    email = Column(String(255), index=True)
    company = Column(String(255))
    location = Column(String(255))

    # 影响力指标
    followers_count = Column(Integer, default=0)
    following_count = Column(Integer, default=0)
    public_repos_count = Column(Integer, default=0)
    public_gists_count = Column(Integer, default=0)

    # 账户信息
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    type = Column(String(20))  # User, Organization

    created_at_db = Column(DateTime, default=datetime.utcnow)
    updated_at_db = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    repositories = relationship(
        "Repository",
        secondary="repository_contributors",
        back_populates="contributors",
    )
    commits = relationship("Commit", back_populates="author")


class RepositoryContributor(Base):
    """仓库-贡献者关联表"""

    __tablename__ = "repository_contributors"

    repository_id = Column(GUID(), ForeignKey("repositories.id"), primary_key=True)
    contributor_id = Column(GUID(), ForeignKey("contributors.id"), primary_key=True)

    contributions_count = Column(Integer, default=0)
    first_contribution_at = Column(DateTime)
    last_contribution_at = Column(DateTime)
    is_core_contributor = Column(Boolean, default=False)  # 核心贡献者标记

    created_at = Column(DateTime, default=datetime.utcnow)


class Commit(Base):
    """提交记录表"""

    __tablename__ = "commits"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    sha = Column(String(40), unique=True, nullable=False)
    repository_id = Column(GUID(), ForeignKey("repositories.id"), nullable=False)
    author_id = Column(GUID(), ForeignKey("contributors.id"))

    message = Column(Text)
    committed_at = Column(DateTime, nullable=False)
    additions = Column(Integer, default=0)
    deletions = Column(Integer, default=0)
    files_changed = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)

    # 关系
    repository = relationship("Repository")
    author = relationship("Contributor", back_populates="commits")

    # 索引
    __table_args__ = (
        Index("idx_commit_repo_date", "repository_id", "committed_at"),
    )


class StarHistory(Base):
    """星标历史记录表"""

    __tablename__ = "star_history"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    repository_id = Column(GUID(), ForeignKey("repositories.id"), nullable=False)
    user_login = Column(String(255), nullable=False)
    starred_at = Column(DateTime, nullable=False)
    user_type = Column(String(20))  # User, Organization

    # 用户影响力（星标时的数据）
    user_followers = Column(Integer)
    user_company = Column(String(255))

    created_at = Column(DateTime, default=datetime.utcnow)

    # 关系
    repository = relationship("Repository", back_populates="star_history")

    # 索引
    __table_args__ = (
        Index("idx_star_repo_date", "repository_id", "starred_at"),
        Index("idx_star_user", "user_login"),
    )


class Issue(Base):
    """问题/议题表"""

    __tablename__ = "issues"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    github_id = Column(Integer, nullable=True)
    repository_id = Column(GUID(), ForeignKey("repositories.id"), nullable=False)
    number = Column(Integer, nullable=False)

    title = Column(String(500))
    state = Column(String(20))  # open, closed
    created_at = Column(DateTime)
    updated_at = Column(DateTime)
    closed_at = Column(DateTime)

    # 统计
    comments_count = Column(Integer, default=0)
    reactions_count = Column(Integer, default=0)

    # 标签
    labels = Column(JSON)

    created_at_db = Column(DateTime, default=datetime.utcnow)


class RepositoryMetrics(Base):
    """仓库度量指标表（时间序列数据）"""

    __tablename__ = "repository_metrics"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    repository_id = Column(GUID(), ForeignKey("repositories.id"), nullable=False)
    measured_at = Column(DateTime, nullable=False)

    # 基础指标
    stars_count = Column(Integer)
    forks_count = Column(Integer)
    watchers_count = Column(Integer)
    contributors_count = Column(Integer)

    # 增长指标
    stars_growth_daily = Column(Integer)
    stars_growth_weekly = Column(Integer)
    stars_growth_monthly = Column(Integer)

    # 活动指标
    commits_count_daily = Column(Integer)
    commits_count_weekly = Column(Integer)
    issues_closed_weekly = Column(Integer)
    pull_requests_merged_weekly = Column(Integer)

    # 社区健康指标
    contributor_diversity_score = Column(Float)  # 0-1
    external_contribution_ratio = Column(Float)  # 0-1
    avg_issue_resolution_hours = Column(Float)

    # 商业可行性指标
    enterprise_adoption_score = Column(Float)  # 0-1
    documentation_quality_score = Column(Float)  # 0-1

    # ROSS指数相关
    ross_index = Column(Float)
    star_acceleration = Column(Float)

    created_at = Column(DateTime, default=datetime.utcnow)

    # 关系
    repository = relationship("Repository", back_populates="metrics")

    # 索引
    __table_args__ = (
        Index("idx_metrics_repo_date", "repository_id", "measured_at"),
        Index("idx_metrics_ross", "ross_index"),
    )


class InvestmentScore(Base):
    """投资评分表"""

    __tablename__ = "investment_scores"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    repository_id = Column(GUID(), ForeignKey("repositories.id"), nullable=False)
    calculated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # 综合评分
    total_score = Column(Float, nullable=False)

    # 分项评分
    growth_score = Column(Float)
    community_score = Column(Float)
    enterprise_score = Column(Float)
    technical_score = Column(Float)
    business_score = Column(Float)

    # 风险评估
    risk_score = Column(Float)
    bus_factor = Column(Integer)
    star_inflation_risk = Column(Float)

    # 预测
    funding_probability_6m = Column(Float)  # 6个月内获得融资概率
    s_curve_position = Column(String(50))  # innovation, early_adoption, growth, maturity

    # 详细数据
    score_details = Column(JSON)
    risk_factors = Column(JSON)

    created_at = Column(DateTime, default=datetime.utcnow)

    # 关系
    repository = relationship("Repository")

    # 索引
    __table_args__ = (
        Index("idx_score_total", "total_score"),
        Index("idx_score_date", "calculated_at"),
    )


class CompanyEmployee(Base):
    """公司员工表（用于LinkedIn关联）"""

    __tablename__ = "company_employees"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    company_id = Column(GUID(), ForeignKey("companies.id"), nullable=False)

    name = Column(String(255))
    email = Column(String(255), index=True)
    linkedin_url = Column(String(500))
    github_login = Column(String(255), index=True)

    title = Column(String(255))
    department = Column(String(100))

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # 关系
    company = relationship("Company", back_populates="employees")

