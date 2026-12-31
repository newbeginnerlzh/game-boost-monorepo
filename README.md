# 游戏代打撮合平台（Monorepo / V1.1）

> 研发计划与状态机定义：[docs/development_plan_v1_1.md](./docs/development_plan_v1_1.md)  
> 生产云端部署手册：[docs/deployment_guide.md](./docs/deployment_guide.md)

## 项目特性（V1.1 全部 4 个垂直切片已交付）

- **账号与实时鉴权**：Argon2 哈希 + JWT（`ver` 声明）+ 邀请码/Turnstile 双开关，封号或改密后旧 Token 即时失效。
- **核心撮合与并发安全**：MySQL 8.0 InnoDB 生成列唯一索引（`uq_app_active`、`uq_task_single_accepted`）+ 固定加锁顺序（先锁 `tasks` 后锁 `task_applications`），消除并发双派与跨表 TOCTOU 撕裂态。
- **动态脱敏与内容风控**：公开 DTO 类型级剥离联系方式，正文正则拦截手机/微信/QQ 绕过与违规词，仅匹配后对当事双方解锁。
- **信用、举报与审计**：完成单数在 `/complete` 结算与评价解耦、公开信用页防 0 评价除零、满 24h 账号 3 人举报自动折叠、滑动窗口限流 `429`、管理员封号联动下架与不可变 `audit_logs`。
- **前后端契约同源**：FastAPI OpenAPI → `openapi-typescript` 自动生成 `frontend/src/api/schema.d.ts`，7 个响应式页面（登录注册、任务大厅、发单编辑、详情撮合、个人中心、公开信用、管理后台）+ 全局错误边界与冷启动唤醒提示。

## 本地快速启动

### 1. 创建本地 MySQL 8.0 数据库（`utf8mb4`）

```powershell
mysql -u root -p < docker\mysql\init.sql
```
*(若 `mysql` 未加入系统 `PATH`，请改为本机 MySQL 安装目录下的 `bin\mysql.exe`；或使用可选容器：`docker compose up -d`，端口 `3307`。)*

### 2. 配置环境变量并初始化数据

复制 `.env.example` 为 `.env` 并替换其中的 `<...>` 占位符（MySQL 密码、`SECRET_KEY`、邀请码与管理员密码），然后执行：

```powershell
cd backend
uv sync --dev
uv run alembic upgrade head
uv run python scripts/seed_games.py
uv run python scripts/create_admin.py
# 可选：录入 5 条示例任务便于体验
uv run python scripts/seed_demo_tasks.py
```

### 3. 启动前后端开发服务

```powershell
# 终端 1：后端 API (http://127.0.0.1:8000)
cd backend
uv run --no-sync uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 终端 2：前端站点 (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev
```

### 4. 常用质量检查与运维命令

```powershell
# 后端全量 lint + MySQL 实库验收测试（含并发压测、EXPLAIN 索引检查与 E2E）
cd backend
uv run --no-sync ruff check .
uv run --no-sync pytest -v

# 信用计数器一致性巡检（加 --fix 自动修复漂移）
uv run --no-sync python scripts/reconcile_user_stats.py

# 同步 OpenAPI 契约至前端并校验构建
uv run --no-sync python scripts/export_openapi.py --output openapi.generated.json
cd ..\frontend
npm run gen:api
npm run typecheck
npm run lint
npm run build
```
