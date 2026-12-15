# 安心保智能保险顾问

面向保险服务场景的全栈 AI Agent 教学项目，基于 Python、FastAPI、LangChain / LangGraph 和 React 构建，覆盖产品咨询与推荐、保险条款问答、保单查询、理赔进度查询及演示订购。

项目通过 LangGraph 编排业务工作流，结合 MinerU 文档解析、阿里云百炼向量模型、Milvus 混合检索与重排，实现父子块 RAG 条款检索。使用 PostgreSQL 保存对话状态与用户业务记录，支持多用户注册登录、SSE 流式回复，以及跨会话查询已确认的演示订购。订购流程包含报价、用户确认、订单查询与取消，全部为教学演示，未支付、未承保。

## 功能

- 多工作流路由，包含保险推荐、理赔服务、演示订购、服务导航、人工服务占位及信息补充。
- 使用 MinerU 解析 PDF，按标题和正文构建父子知识块。
- 阿里云百炼向量模型与 Milvus BM25 混合检索，通过重排召回条款并回查完整章节。
- PostgreSQL Checkpointer 保存多轮对话，SSE 输出回复、结束和错误事件。
- 注册、登录、退出及 Cookie 会话管理，密码采用 Argon2 哈希。
- 按登录用户隔离会话、保单、理赔案件、报价和订单。
- 用户确认演示报价后创建订单，支持重复确认幂等、过期校验、查询与取消。
- Agent 查询数据库中的订购记录，支持跨会话询问已订购的保险。

演示订购未支付、未承保，不产生正式保单。参考金额使用产品起步价。人工服务节点为占位入口。

## 目录

- agent-service/ 包含 Python 后端、Agent、RAG 和测试。
- frontend/ 包含 React 前端。
- deploy/ 包含 PostgreSQL、Milvus 等基础设施与初始化 SQL。

## 运行环境

- Python 3.14 或更高版本与 uv
- Node.js 20 或更高版本与 npm
- Docker 和 Docker Compose
- DeepSeek、阿里云百炼、MinerU 的可用 API 凭证

## 本地启动

以下命令以 PowerShell 为例，在项目根目录执行。

### 1. 配置并启动基础设施

    Copy-Item deploy/.env.example deploy/.env
    Copy-Item deploy/milvus/user.yaml.example deploy/milvus/user.yaml
    cd deploy
    docker compose up -d postgres etcd minio milvus
    docker compose ps
    cd ..

启动前编辑 deploy/.env 中的数据库和 MinIO 密码，并在 deploy/milvus/user.yaml 填入自己的百炼 API Key，用于 Milvus 端的重排服务。

数据库初始化 SQL 在首次创建 PostgreSQL 数据卷时执行，包含产品、保单、理赔和演示数据。已有数据卷需要自行核对数据库结构。

### 2. 配置后端

    Copy-Item agent-service/.env.example agent-service/.env
    cd agent-service
    uv sync

编辑 .env，填写三个平台的凭证，并使数据库地址、名称、用户名和密码与部署配置一致。系统环境变量可能覆盖 .env。

### 3. 导入条款

自行准备有权使用的保险条款 PDF，放到 agent-service/data/raw/kb/。文件名应与数据库产品的 clause_name 一致。

在 agent-service 目录执行：

    uv run python -m scripts.ingest_rag

此步骤会访问文档解析和模型服务，并更新知识库。

### 4. 启动后端

    uv run python -m app.main

后端默认地址为 http://127.0.0.1:8001，接口文档为 http://127.0.0.1:8001/docs。启动依赖 PostgreSQL 和 Milvus 可用，并会创建缺失的认证及订单表。

### 5. 启动前端

另开终端，在项目根目录执行：

    cd frontend
    npm ci
    npm run dev

浏览器访问 http://localhost:5173。默认代理后端 127.0.0.1:8001，可通过 frontend/.env.example 调整。

首页进入“登录 → 注册”创建自己的账号。初始化 SQL 中的演示账号使用占位密码哈希。

## 演示操作

1. 注册并登录，向顾问发送“你能做什么”。
2. 询问保险产品或输入“查看我的保单”“查询理赔进度”。
3. 从产品详情或顾问页进入“演示订购”。
4. 选择产品，获取演示报价并明确确认订购。
5. 在“我的演示订单”查看或取消。
6. 新建聊天会话，询问“我订购过哪些保险”。

新账号默认没有保单和理赔数据，可通过教学数据准备流程自行添加所属记录。

## 测试与构建

    cd agent-service
    uv run python -m unittest discover -s tests -v
    cd ../frontend
    npm run build

目前包含 15 项后端测试，使用本地数据库和模拟模型验证认证、用户隔离、Agent 工具调用、SSE、订单幂等和跨会话查询。真实 PostgreSQL、Milvus 与外部模型服务需要单独联调。

## 配置和数据

密钥仅保存在本地 .env 与 Milvus 配置中。仓库提供脱敏示例，条款 PDF、Notebook、本地数据库文件、虚拟环境和构建产物由本地自行准备。

本地 HTTP 开发默认 AUTH_COOKIE_SECURE=false。部署 HTTPS 时应设置 AUTH_COOKIE_SECURE=true，并按实际前端域名调整后端 CORS 配置。
