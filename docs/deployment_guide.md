# V1.1 生产部署与灰度上线手册

本文档对应研发计划 Slice 4，提供从本地 MySQL 8.0 到云端生产的零踩坑上线步骤与自检清单。

---

## 一、推荐云端拓扑（与本地 MySQL 8.0 保持 Dev/Prod Parity）

| 组件 | 免费试跑方案（推荐海外/小圈子） | 国内直连稳定方案（面向中国大陆玩家） |
| :--- | :--- | :--- |
| **数据库** | **TiDB Cloud Starter**（免费，兼容 MySQL 8.0 协议，5 GiB，免绑卡） | 阿里云 / 腾讯云轻量云自建 MySQL 8.0 或基础版 RDS |
| **后端 API** | **Render Web Service**（直接使用根目录 `render.yaml` + `backend/Dockerfile`） | 同台国内轻量云 Docker 运行 `backend/Dockerfile` + Nginx HTTPS |
| **前端静态站** | **Cloudflare Workers (Static Assets)**（`frontend/wrangler.jsonc` + 绑定自有域名） | 腾讯云 EdgeOne / 阿里云 OSS+CDN（已备案域名） |

> **关键提醒**：
> 1. 面向中国大陆用户时，`*.pages.dev`、`*.workers.dev` 与 `*.onrender.com` 默认二级域名存在间歇性网络干扰，**请务必绑定自有独立域名**。
> 2. 生产模式（`APP_ENV=production`）内置了启动安全护栏：若 `DEBUG=true`、`SECRET_KEY` 含 `dev-only` 或长度不足 32 位、或 `CORS_ORIGINS` 包含通配符 `*`，后端将**主动拒绝启动**。

---

## 二、分步上线操作

### 1. 开通云端 MySQL 并执行迁移与种子

以 **TiDB Cloud Starter** 为例：
1. 在控制台创建免费 Starter 集群，新建数据库 `game_boost_prod`（`utf8mb4`）。
2. 复制连接参数，按以下格式拼装 `DATABASE_URL` 并开启 `DATABASE_SSL_REQUIRED=true`：
   ```text
   DATABASE_URL=mysql+aiomysql://<user>:<password>@<host>:4000/game_boost_prod?charset=utf8mb4
   DATABASE_SSL_REQUIRED=true
   ```
3. 本地设置临时环境变量后执行生产迁移与初始化（注意先改强密码 `SEED_ADMIN_PASSWORD`）：
   ```powershell
   cd backend
   uv run alembic upgrade head
   uv run python scripts/seed_games.py
   uv run python scripts/create_admin.py
   ```
   *(如需录入 5 条示例种子任务方便冷启动试跑，可额外运行 `uv run python scripts/seed_demo_tasks.py`。)*

### 2. 部署后端 API（Render 或 Docker VPS）

- **Render Blueprint**：将仓库推送至 GitHub，在 Render 控制台选择 **New → Blueprint** 导入仓库，按 `render.yaml` 填入：
  - `DATABASE_URL`（云端 MySQL 连接串）
  - `CONTACT_ENCRYPTION_KEY`（独立 Fernet 加密密钥，生成命令：`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`，支持逗号分隔双密钥实现无缝轮换）
  - `TRUSTED_PROXY_COUNT`（Render / 单层反代填 `1`，直连填 `0`）
  - `CORS_ORIGINS`（填精准前端 HTTPS 域名，如 `https://boost.yourdomain.com`）
  - `DEFAULT_INVITE_CODE`（自定义内测邀请码）
- **自建轻量云 Docker**：
  ```bash
  docker build -t game-boost-api ./backend
  docker run -d --name game-boost-api --restart unless-stopped \
    -p 127.0.0.1:8000:8000 --env-file .env.prod game-boost-api
  ```
- 验证探针：`GET https://<api-domain>/healthz` 返回 `200`，`GET https://<api-domain>/readyz` 返回 `{"status":"ready","database":"ok"}`。

### 3. 部署前端静态站（Cloudflare Workers Static Assets）

```powershell
cd frontend
$env:VITE_API_BASE_URL = "https://<your-api-domain>"
npm ci
npm run build
npx wrangler deploy
```

`frontend/wrangler.jsonc` 已配置 `"not_found_handling": "single-page-application"`，确保直接刷新 `/tasks/123`、`/users/5`、`/admin` 等深层路由不会出现 404。

---

## 三、灰度上线前安全与回归自检清单

- [ ] `GET /docs` 与 `GET /openapi.json` 在生产域名返回 **404**（生产已关闭文档外露）。
- [ ] 任意接口响应头包含 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Strict-Transport-Security` 与 `X-Request-ID`。
- [ ] 管理员账号已修改默认密码（勿使用 `.env.example` 中的 `ChangeMe123!`）。
- [ ] 在手机浏览器上完成双账号冒烟测试：注册（邀请码）→ 发单 → 申请 → 撤回 → 重申 → 选人 → 联系方式解锁 → 完成 → 互评 → 信用页核对 → 举报与管理员后台处理。
- [ ] 定期巡检数据一致性：`uv run python scripts/reconcile_user_stats.py` 应输出 `OK: zero counter drift across all users.`。
