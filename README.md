# GitHub Investment Analyzer

基于GitHub数据的自动化创业公司投资分析平台，通过系统化分析开源项目活动来识别具有高增长潜力的早期投资机会。

## 核心功能

### 1. ROSS指数（Repository Open Source Success Index）
- **星标增长加速度**：计算项目增长动能
- **贡献者多样性**：评估社区健康度
- **企业采用信号**：检测Fortune 500公司参与度
- **活动指标**：分析提交频率和问题解决速度

### 2. 投资评分系统
- **增长潜力评估**：基于历史数据预测未来增长
- **商业可行性分析**：检测商业化准备度
- **风险评估**：识别技术债务和可持续性风险
- **融资概率预测**：6-12个月内获得融资的可能性

### 3. 自动化数据收集
- GitHub REST & GraphQL API集成
- 智能速率限制管理（支持15,000请求/小时）
- 公司域名搜索和员工关联发现
- 实时数据更新和历史趋势分析

## 快速开始

### 环境要求
- Python 3.9+
- PostgreSQL 13+
- Redis 6+
- Docker & Docker Compose（可选）

### 安装步骤

1. **克隆仓库**
```bash
git clone https://github.com/yourusername/github-investment-analyzer.git
cd github-investment-analyzer
```

2. **设置环境变量**
```bash
cp .env.example .env
# 编辑.env文件，填入你的GitHub Token和数据库配置
```

3. **使用Docker Compose启动（推荐）**
```bash
docker-compose up -d
```

4. **或手动安装**
```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 初始化数据库
python -m src.database.init_db

# 启动应用
python -m src.main
```

### API访问
- 主API：http://localhost:8000
- API文档：http://localhost:8000/docs
- Prometheus指标：http://localhost:9090/metrics
- Grafana仪表板：http://localhost:3000 (admin/admin)

## 主要API端点

### 分析仓库
```bash
POST /api/v1/repositories/analyze
{
  "owner": "microsoft",
  "repo": "vscode"
}
```

### 搜索高潜力项目
```bash
GET /api/v1/repositories/search?min_stars=100&min_score=70
```

### 获取趋势项目
```bash
GET /api/v1/analysis/trending?time_period=week&limit=10
```

### 批量分析
```bash
POST /api/v1/analysis/batch
{
  "repositories": ["owner1/repo1", "owner2/repo2"]
}
```

## 投资评分解读

### 总分范围：0-100
- **80-100分**：强烈建议投资 - 卓越的增长潜力和市场采用度
- **65-79分**：建议投资 - 良好的发展前景
- **50-64分**：持续关注 - 有潜力但需要更多验证
- **<50分**：谨慎考虑 - 风险较高或增长乏力

### 关键指标
- **ROSS指数**：综合技术活跃度指标
- **星标加速度**：增长动能的关键指标
- **企业采用度**：Fortune 500公司的参与程度
- **巴士因子**：项目对关键人员的依赖度
- **商业准备度**：商业化基础设施成熟度

## 数据源与隐私

- 所有数据来自公开的GitHub API
- 不收集任何私有仓库信息
- 遵守GitHub API使用条款和速率限制
- 数据仅用于投资分析目的

## 架构设计

### 技术栈
- **后端**：FastAPI + SQLAlchemy + Celery
- **数据库**：PostgreSQL（结构化数据）+ InfluxDB（时序数据）
- **缓存**：Redis
- **消息队列**：Kafka（可选）
- **监控**：Prometheus + Grafana

### 核心模块
- `api/`：RESTful API接口
- `analyzers/`：分析引擎（ROSS指数、投资评分等）
- `collectors/`：数据收集器
- `models/`：数据模型
- `tasks/`：异步任务和调度

## 贡献指南

欢迎提交Issue和Pull Request！请确保：
1. 遵循现有代码风格
2. 添加适当的测试
3. 更新相关文档

## 许可证

MIT License - 详见[LICENSE](LICENSE)文件

## 免责声明

本工具仅提供数据分析和参考信息，不构成投资建议。投资决策应基于全面的尽职调查和专业判断。

## 联系方式

- 项目主页：[GitHub](https://github.com/yourusername/github-investment-analyzer)
- 问题反馈：[Issues](https://github.com/yourusername/github-investment-analyzer/issues)
- 邮箱：your-email@example.com