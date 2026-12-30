# 游戏代打撮合平台 V1.1 研发计划（软件工程重构版）

> **核心变更（相较 V1.0）**：
> 1. **数据库基线统一为 MySQL 8.0（InnoDB）**：消除 SQLite 切云库的 Dev/Prod 差异，提供 MySQL 原生生成列 + 唯一索引方案替代部分唯一索引，云端对齐 MySQL 生态。
> 2. **水平瀑布改垂直切片 + Walking Skeleton**：第 3 天打通线上可运行骨架，第 8 天上线首条真实用户闭环，将集成与部署风险前置。
> 3. **显式冻结状态机、系统不变式与能力位契约**：分离业务生命周期与风控可见性状态，明确跨表加锁顺序防死锁与 TOCTOU 竞态。
> 4. **全切片绑定自动化验收测试 + 预留 4 天风险缓冲**：用 `pytest` 真并发与权限矩阵测试替代手工“连点”，按 MoSCoW 拆分 P0 / P1 防止范围蔓延。

---

## 一、MySQL 8.0 技术基线与工程约束（Dev/Prod Parity）

### 1. 环境与云栈对齐
| 层级 | 本地开发（Dev） | 线上生产（Prod） | 工程说明 |
| :--- | :--- | :--- | :--- |
| **数据库** | 本地 MySQL 8.0（原生或 Docker `mysql:8.0`） | **TiDB Cloud Starter**（免费，兼容 MySQL 8.0 协议，5 GiB 存储，免绑卡）或轻量云自建 MySQL 8.0 | 同源 MySQL 协议与语法；*注：Aiven 免费 MySQL 已于 2026 年 12 月下线，不再选用* |
| **后端 API** | FastAPI + SQLAlchemy 2.0 Async + `aiomysql` + Alembic | Render Web Service（或国内轻量云） | Windows 下 `aiomysql` + `pymysql` 为纯 Python 驱动，免 C 扩展编译坑 |
| **前端** | React / Vue + TypeScript + TanStack Query | Cloudflare Workers (Static Assets) / 国内静态托管 | 用服务端状态库（TanStack Query）隔离缓存，拒绝把列表/详情手写进全局 Store |
| **契约同步** | FastAPI OpenAPI Schema → `openapi-typescript` | CI 强校验前后端契约一致 | Monorepo 单一事实来源（SSOT），禁止手写双份 DTO 类型 |
| **人机/防刷** | `.env` 开关隔离（本地关闭） | 推荐 V1.1 优先**邀请码开关**（内测/社群），公网再叠加验证码 | 国内直连环境避免强依赖海外免费 Turnstile 导致注册阻断 |

### 2. MySQL 8.0 专项工程铁律（开工前必设）
1. **字符集与严格模式**：建库强制 `CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci`（防 Emoji 昵称/标题报错）；开启 `STRICT_TRANS_TABLES`。
2. **时间字段统一**：全部时间列用 `DATETIME(6)` 并在应用层强制写入 UTC，不用 `TIMESTAMP`（避开 2038 上限与会话时区隐式转换坑）。
3. **无部分唯一索引的 MySQL 8.0 标准解法（生成列 + 唯一索引）**：
   - MySQL 不支持 `CREATE UNIQUE INDEX ... WHERE ...`，利用 **STORED 生成列 + 唯一索引允许多个 `NULL`** 的特性在数据库层硬兜底不变式：
   ```sql
   -- 表 task_applications 中的两条数据库级护栏：
   -- 1) 同一用户对同一任务最多 1 条活跃申请（PENDING/ACCEPTED），撤回或被拒后允许重新申请并保留历史行
   active_guard TINYINT GENERATED ALWAYS AS (
     CASE WHEN status IN ('PENDING', 'ACCEPTED') THEN 1 ELSE NULL END
   ) STORED,
   -- 2) 同一任务全局最多 1 条 ACCEPTED 申请（杜绝并发双派）
   accepted_guard TINYINT GENERATED ALWAYS AS (
     CASE WHEN status = 'ACCEPTED' THEN 1 ELSE NULL END
   ) STORED,

   UNIQUE KEY uq_app_active (task_id, applicant_id, active_guard),
   UNIQUE KEY uq_task_single_accepted (task_id, accepted_guard)
   ```
4. **InnoDB 行锁顺序与防死锁**：MySQL 默认隔离级别为 `REPEATABLE READ`（含间隙锁），所有跨表写事务强制按**主键固定顺序加锁**：先 `SELECT ... FROM tasks WHERE id = :tid FOR UPDATE`，再操作 `task_applications` 主键或条件更新，严禁反向加锁。
5. **Alembic 非事务 DDL 防护**：MySQL 的 `ALTER TABLE` 会触发隐式提交（失败无法整批回滚）。每个迁移版本必须保持小而原子，并在 CI 中用临时 MySQL 库跑通 `upgrade head -> downgrade -1 -> upgrade head`。
6. **后端强分层**：严格划分 `routers/`（参数解析与鉴权依赖）→ `services/`（状态机、事务、脱敏、审计）→ `models/` & `schemas/`（独立公开 DTO 与解锁 DTO）。

---

## 二、核心状态机与系统不变式定义（阶段 0 冻结）

### 1. 正交状态拆分（解耦业务流与风控流）
为避免举报隐藏或管理员操作破坏任务原业务状态，任务状态拆为两个正交字段：
- **业务状态 `tasks.status`**：`OPEN`（招募中） / `IN_PROGRESS`（进行中） / `COMPLETED`（已完成） / `CANCELLED`（已取消）
- **可见性状态 `tasks.visibility`**：`VISIBLE`（正常展示） / `AUTO_HIDDEN`（达举报阈值自动折叠，待审） / `REMOVED`（管理员强制下架）
- **申请状态 `task_applications.status`**：`PENDING`（待选） / `ACCEPTED`（已中选） / `REJECTED`（未中选/已关闭） / `WITHDRAWN`（已撤回），附 `close_reason` 记录关闭原因（`OTHER_SELECTED` / `TASK_CANCELLED` / `TASK_REOPENED` / `ADMIN_REMOVED`）。

```mermaid
stateDiagram-v2
    [*] --> OPEN : 发单 (POST /tasks)
    OPEN --> IN_PROGRESS : 选定打手 (POST /accept)
    OPEN --> CANCELLED : 取消任务 (POST /cancel)
    IN_PROGRESS --> COMPLETED : 确认完成 (POST /complete)
    IN_PROGRESS --> OPEN : 重开任务 (POST /reopen, <=2次)
    IN_PROGRESS --> CANCELLED : 中途取消 (POST /cancel)
    COMPLETED --> [*]
    CANCELLED --> [*]
```

### 2. 任务状态转移矩阵（Task State Transition Matrix）
| 当前状态 | 动作 | 合法主体 | 前置守卫（Guard） | 目标状态 | 同事务原子副作用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `(新建)` | `POST /tasks` | 未封禁登录用户 | 限流放行；敏感词与正文联系方式正则拦截通过 | `OPEN` | `visibility = 'VISIBLE'`，写入任务 |
| `OPEN` | `PATCH /tasks/{id}` | 发单人 | `visibility = 'VISIBLE'` | `OPEN` | 允许编辑任务信息；一旦进入 `IN_PROGRESS` 永久禁止修改核心需求与报酬 |
| `OPEN` | `POST /tasks/{id}/accept` | 发单人 | `visibility = 'VISIBLE'`；目标申请 `PENDING` 且打手未封禁 | `IN_PROGRESS` | **先锁 `tasks` 行再锁申请行**；校验任务 `OPEN` 且目标申请 `PENDING`（防选人与撤回 TOCTOU 竞态）；目标申请置 `ACCEPTED`，其余 `PENDING` 批量置 `REJECTED`（`OTHER_SELECTED`）；写 `matched_application_id` 与 `accepted_booster_id` |
| `OPEN` | `POST /tasks/{id}/cancel` | 发单人 | — | `CANCELLED` | 同任务所有 `PENDING` 申请批量置 `REJECTED`（`TASK_CANCELLED`） |
| `IN_PROGRESS` | `POST /tasks/{id}/complete` | 发单人 | — | `COMPLETED` | 写 `completed_at`；**在此结算双方完成单数**（发单人 `completed_as_poster + 1`，打手 `completed_as_booster + 1`）；开放双向互评 |
| `IN_PROGRESS` | `POST /tasks/{id}/reopen` | 发单人 | `visibility = 'VISIBLE'` 且 `reopen_count < 2` | `OPEN` | 原 `ACCEPTED` 申请置 `REJECTED`（`TASK_REOPENED`，释放 `accepted_guard`）；清空匹配字段；`reopen_count + 1`；记发单人异常重开计数 |
| `IN_PROGRESS` | `POST /tasks/{id}/cancel` | 发单人 | — | `CANCELLED` | 原 `ACCEPTED` 申请置 `REJECTED`（`TASK_CANCELLED`）；记发单人匹配后取消计数；**不开放互评，但允许当事打手举报** |
| `COMPLETED` / `CANCELLED` | 任意变更动作 | 任何人 | — | **拒绝** | 统一返回 `409 Conflict` |

### 3. 申请状态转移矩阵（Application State Transition Matrix）
| 当前状态 | 动作 | 合法主体 | 前置守卫 | 目标状态 | 关键副作用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `(新建)` | `POST /tasks/{id}/applications` | 非发单人且未封禁 | 任务 `OPEN` 且 `VISIBLE`；无活跃申请 | `PENDING` | `active_guard = 1`，MySQL 唯一索引防并发重复申请 |
| `PENDING` | `POST /applications/{id}/withdraw` | 申请者本人 | `status = 'PENDING'` | `WITHDRAWN` | `active_guard = NULL`；历史保留，允许后续新建申请行重申 |
| `PENDING` | 发单人选定 / 选定他人 / 取消 | 发单人 | 任务行锁保护下校验 `PENDING` | `ACCEPTED` / `REJECTED` | 中选者 `accepted_guard = 1`；未中选者 `active_guard = NULL` |
| `ACCEPTED` | 任务重开 / 取消 | 发单人 | 任务行锁保护 | `REJECTED` | 两个 guard 列归 `NULL`，写 `close_reason` |
| `WITHDRAWN` / `REJECTED` | 任何原地变更 | 任何人 | — | **终态拒绝** | 返回 `409 Conflict`；重申必须新建记录 |

### 4. 7 条不可违反的系统不变式（System Invariants）
1. **单中选不变式**：任意任务最多 1 条 `ACCEPTED` 申请（`uq_task_single_accepted` 数据库兜底），且 `status = 'IN_PROGRESS'` 当且仅当 `accepted_booster_id IS NOT NULL`。
2. **单活跃申请不变式**：同一用户对同一任务最多 1 条 `PENDING`/`ACCEPTED` 申请（`uq_app_active` 兜底）。
3. **脱敏零泄露不变式**：仅当 `status IN ('IN_PROGRESS', 'COMPLETED')` 且当前用户为发单人或中选打手时，才构造并下发 `MatchedContactOut`；公开接口 DTO 类型上**根本不包含**联系方式字段。
4. **完成单数与评价解耦不变式**：完成单数只在 `/complete` 事务内结算一次；互评限制 `status = 'COMPLETED'` 且 `(task_id, reviewer_id)` 全局唯一，仅更新好评/差评统计。
5. **封禁与改密即时生效不变式**：`get_current_user` 校验 `user.is_banned == False` 且 `jwt.ver == user.token_version`，封禁或改密后旧 Token 下一次请求立即失效。
6. **固定加锁序不变式**：跨表事务必先锁 `tasks` 主键，再锁 `task_applications`，杜绝 InnoDB 死锁。
7. **审计不可篡改不变式**：所有管理员操作与系统自动折叠动作均在同一事务写入只追加的 `audit_logs` 表。

### 5. 详情页能力位契约（防前后端权限逻辑重复）
`GET /tasks/{id}` 响应除任务主体外，统一返回派生视图字段，前端只按能力位渲染 UI，不手写状态权限推断：
```json
{
  "viewer_role": "GUEST | STRANGER | APPLICANT | MATCHED_BOOSTER | POSTER | ADMIN",
  "allowed_actions": ["apply", "withdraw", "edit", "accept_applicant", "complete", "cancel", "reopen", "review", "report", "view_contact"],
  "matched_contact": null
}
```

### 6. 核心表清单（7 张表）
| 表名 | 核心职责 | 关键约束 / 索引 |
| :--- | :--- | :--- |
| `users` | 账号、密码哈希、角色、`is_banned`、`token_version`、发单/接单完成计数、好差评计数 | `UNIQUE(username)` |
| `game_options` | 游戏与区服字典（V1.1 P0 用种子脚本维护） | `UNIQUE(game_name, server_name)` |
| `tasks` | 任务主体、`status`、`visibility`、`poster_contact`、匹配外键、`reopen_count` | 联合索引 `(visibility, status, game_option_id, created_at)` |
| `task_applications` | 申请记录、`status`、`close_reason`、`active_guard`、`accepted_guard` | `uq_app_active`、`uq_task_single_accepted` |
| `reviews` | 双向互评（`rating`: GOOD/BAD、`comment`） | `UNIQUE(task_id, reviewer_id)` |
| `reports` | 举报记录（`target_task_id`、`reporter_id`、`reason`、`handle_status`） | `UNIQUE(target_task_id, reporter_id)` |
| `audit_logs` | 管理员操作与自动风控不可变审计日志 | 索引 `(target_type, target_id, created_at)` |

---

## 三、垂直切片里程碑总览（4 周 / 28 天，含 4 天缓冲）

| 切片 | 预计周期 | 核心交付物（前后端 + 测试 + 部署同步闭环） | 切片完成门禁（Definition of Done） |
| :--- | :--- | :--- | :--- |
| **Slice 0：底座与可运行骨架** | 第 1~3 天 | Monorepo、本地 MySQL 8.0、7 表迁移、OpenAPI 类型生成、CI、云端首通 | 本地与线上 `/readyz` 均返回 DB OK；CI 跑通 lint + 迁移升降级测试 |
| **Slice 1：闭环① 账号与大厅** | 第 4~8 天 | 注册登录、JWT 实时吊销、发单/编辑、任务大厅（前后端齐通上线） | 线上可注册、发单、筛选浏览；自动化断言公开列表零泄露联系方式 |
| **Slice 2：闭环② 核心撮合与脱敏** | 第 9~15 天 | 申请/撤回/重申、原子选人、动态脱敏、完成/取消/重开、详情页与个人中心 | **真并发 10 路压测 + 4×4 越权脱敏矩阵 + 状态机非法边测试 100% 绿灯** |
| **Slice 3：闭环③ 信用、风控与后台** | 第 16~20 天 | 双向互评、公开信用页、防刷举报折叠、限流、管理后台与审计日志 | 封号旧 Token 即时 403、新号举报不触发折叠、审计日志全覆盖测试通过 |
| **Slice 4：适配、加固与灰度** | 第 21~24 天 | 全 7 页移动端适配、生产安全基线、`EXPLAIN` 慢查检查、E2E 冒烟与灰度内测 | 手机浏览器全链路无报错，完成小范围真实玩家灰度试跑 |
| **Buffer / P1 弹性周** | 第 25~28 天 | 缺陷修复缓冲（优先） + 可选 P1 功能 | 消化内测反馈，确保零 P0/P1 严重缺陷 |

---

## 四、分切片开发任务与验收清单

### Slice 0：工程底座、契约冻结与可运行骨架（第 1~3 天）

- [ ] **0.1 初始化 Monorepo 与工程质量门禁**
  - 建立 `backend/`、`frontend/`、`.gitignore`、`.env.example`；配置后端 `ruff` + `pytest` 与前端 `eslint` + `tsc`。
  - 配置 GitHub Actions CI：每次 Push 启动 MySQL 8.0 Service Container，自动执行 lint、类型检查、Alembic 升降级与单元测试。
- [ ] **0.2 本地 MySQL 8.0 与全部 7 张表首次迁移**
  - 启动本地 MySQL 8.0（强制 `utf8mb4`），编写 7 张表 SQLAlchemy 2.0 模型（含 `active_guard` / `accepted_guard` 生成列唯一索引），执行首次 Alembic 迁移并编写游戏/区服种子脚本与管理员初始化脚本。
- [ ] **0.3 基础可观测性与统一异常中间件**
  - 实现 `/healthz`（进程存活）、`/readyz`（执行 `SELECT 1` 验证 MySQL 连通性）；为每个请求注入 `X-Request-ID` 结构化日志；全局拦截未捕获异常（生产环境屏蔽 Traceback，返回统一错误码与 `request_id`）。
- [ ] **0.4 打通 OpenAPI 前端类型生成与首次云端部署（Walking Skeleton）**
  - 搭建前端空工程、路由骨架与 `openapi-typescript` 生成脚本；开通云端 MySQL（TiDB Cloud Starter 或自建）与前后端托管，**第 3 天即在线上打通 `/readyz` 与精准 CORS**。

> **Slice 0 验收测试**：
> - `T0-1`：CI 中临时 MySQL 执行 `alembic upgrade head -> downgrade base -> upgrade head` 无报错；
> - `T0-2`：故意插入 Emoji 标题与两条重复 `PENDING` 申请，验证 `utf8mb4` 正常存储且 MySQL 唯一索引拦截重复申请；
> - `T0-3`：线上 HTTPS 域名访问前端页面并成功请求后端 `/readyz` 返回 `200`。

---

### Slice 1：垂直闭环① —— 账号鉴权、发单与任务大厅（第 4~8 天）

- [ ] **1.1 后端账号体系与实时鉴权依赖**
  - 实现注册（支持 `INVITE_CODE_REQUIRED` 邀请码与 `TURNSTILE_ENABLED` 双开关）、登录（`argon2`/`bcrypt` 哈希 + JWT 含 `ver` 声明）、`GET /auth/me`。
  - `get_current_user` 校验数据库 `is_banned == False` 且 `jwt.ver == user.token_version`。
- [ ] **1.2 后端任务发布、编辑与大厅筛选接口**
  - 实现 `POST /tasks`、`PATCH /tasks/{id}`（仅 `OPEN` 状态且发单人本人可改）、`GET /tasks`（按游戏、区服、状态、关键词分页筛选，强制 `visibility = 'VISIBLE'`）。
  - 响应绑定严格不含 `poster_contact` 的 `TaskPublicOut` DTO；发布/编辑时做基础敏感词与正文微信号/QQ/手机号正则拦截。
- [ ] **1.3 前端基础设施与 3 个核心页面**
  - 封装 API 请求层（自动带 `Bearer Token`、401 清理跳登录、全局报错 Toast、**冷启动长超时 65s + “正在唤醒服务器”提示**）与 TanStack Query 客户端。
  - 开发**① 登录/注册页**、**② 任务大厅页**（动态游戏/区服筛选 + 状态标签 + 分页 + 空状态）、**③ 发布/编辑任务页**（区服联动 + 发单前防诈骗强勾选）。

> **Slice 1 验收测试（自动化 pytest + 联调）**：
> - `T1-1`（鉴权安全）：篡改 `token_version` 或置 `is_banned=True` 后，持未过期旧 JWT 访问 `/auth/me` 与 `POST /tasks` 立即返回 `401/403`；
> - `T1-2`（零泄露防呆）：`GET /tasks` 返回的原始 JSON 字符串递归扫描，断言绝对不包含 `poster_contact` 键名与测试联系方式明文；
> - `T1-3`（内容防绕过）：发单描述中包含手机号/微信正则特征时被正确拦截返回 `400`；非 `OPEN` 状态任务调用 `PATCH /tasks/{id}` 返回 `409`；
> - `T1-4`（端到端）：部署至线上，完成注册 → 发单 → 大厅筛选可见全链路。

---

### Slice 2：垂直闭环② —— 申请、原子选人、动态脱敏与全生命周期（第 9~15 天）

- [ ] **2.1 后端申请、撤回、重申与列表查询**
  - 实现 `POST /tasks/{id}/applications`（拦申请自己、拦非 `OPEN`/`VISIBLE` 任务、靠 `uq_app_active` 拦重复申请）、`POST /applications/{id}/withdraw`、`GET /tasks/{id}/applications`（仅发单人可见）。
- [ ] **2.2 后端核心原子选人事务（防双派与跨表 TOCTOU）**
  - 实现 `POST /tasks/{id}/accept`：事务内严格按 **先锁 `tasks` 主键行 → 再条件更新目标申请行 `WHERE id = :aid AND task_id = :tid AND status = 'PENDING'`** 顺序执行，校验受影响行数为 1，其余 `PENDING` 申请批量置 `REJECTED`（`OTHER_SELECTED`）。
- [ ] **2.3 后端任务详情能力位与类型隔离动态脱敏**
  - 实现 `GET /tasks/{id}`：在 Service 层计算 `viewer_role` 与 `allowed_actions`；仅当授权包含 `view_contact` 时组装 `MatchedContactOut`（含双方联系方式），否则返回 `null`。
- [ ] **2.4 后端任务完成、取消、重开与个人中心接口**
  - 实现 `/complete`（事务内结算 `completed_as_poster` 与 `completed_as_booster`）、`/cancel`、`/reopen`（限 `reopen_count < 2`，释放 `accepted_guard`）、`GET /me/tasks`、`GET /me/applications`。
- [ ] **2.5 前端最核心 2 页：任务详情页与个人中心页**
  - 开发**④ 任务详情与撮合交互页**：拆分为 `ApplicantPanel`、`PosterReviewList`、`MatchedContactBox` 子组件，完全按后端 `viewer_role` + `allowed_actions` 渲染，提交动作后通过 TanStack Query 自动失效刷新缓存。
  - 开发**⑤ 个人中心页**：发单记录 / 申请记录双 Tab，集成撤回、取消、完成、重开操作（重开时二次弹窗强提示“原打手已获取过联系方式”）。

> **Slice 2 验收测试（核心自动化门禁，必须全部 100% 通过）**：
> - `T2-1`（真并发选人压测）：使用 `asyncio.gather` 同时发 10 个选人请求（含同时选不同打手），断言**恰好 1 次 `200`、9 次 `409`**，且库中恰有 1 条 `ACCEPTED`、其余全 `REJECTED`；
> - `T2-2`（跨表 TOCTOU 竞态测试）：并发执行“发单人选定打手 A”与“打手 A 撤回申请”，断言最终态必须满足不变式（要么任务 `IN_PROGRESS` 且申请 `ACCEPTED`，要么任务 `OPEN` 且申请 `WITHDRAWN`，绝不出现“任务进行中但申请已撤回”的撕裂状态）；
> - `T2-3`（4×4 脱敏与越权矩阵测试）：参数化测试覆盖 `[游客, 陌生人, 未中选申请者, 中选打手, 发单人] × [OPEN, IN_PROGRESS, COMPLETED, CANCELLED]` 共 20 种组合，断言仅 `(发单人/中选打手) × (IN_PROGRESS/COMPLETED)` 能看到联系方式，且非发单人请求申请列表恒返回 `403`；
> - `T2-4`（重申与重开生命周期测试）：验证 `申请 → 撤回 → 重申` 成功且保留两条历史记录；验证 `选人 → 重开 → 原被拒打手重申` 成功且 `reopen_count` 达上限 2 次后第 3 次返回 `409`；验证 `/complete` 仅增加 1 次双方完成单数，重复调用返回 `409`。

---

### Slice 3：垂直闭环③ —— 双向互评、公开信用、风控与管理后台（第 16~20 天）

- [ ] **3.1 后端双向互评与公开信用档案**
  - 实现 `POST /tasks/{id}/reviews`（校验任务 `COMPLETED`、当事双方身份、每人每单限评 1 次，仅累加对方好/差评计数）。
  - 实现 `GET /users/{id}/profile`（返回注册时间、`completed_as_poster`、`completed_as_booster`、好评率——0 评价返回 `null` 防除零、历史评价分页）。
- [ ] **3.2 后端举报防刷、自动折叠与限流**
  - 实现 `POST /tasks/{id}/reports`（`UNIQUE(target_task_id, reporter_id)` 防单人重复举报；注册满 24h 的有效账号举报达 3 人自动置 `visibility = 'AUTO_HIDDEN'` 并写 `audit_logs`；单用户每日举报上限限流）。
  - 为登录、注册、发单、申请接口接入限流策略（部署时确认单 worker 或共享存储计数）。
- [ ] **3.3 后端管理员接口与审计追踪**
  - 实现 `require_admin` 依赖与接口：举报工单分页、驳回举报（恢复 `VISIBLE`）/ 强制下架（置 `REMOVED` 并关闭 `PENDING` 申请）、封禁/解封用户（封禁联动下架其 `OPEN` 任务并更新 `is_banned = True`；对其 `IN_PROGRESS` 任务在详情页注入风险警告标识），所有操作同事务写入 `audit_logs`。
- [ ] **3.4 前端补齐最后 2 页与交互弹窗**
  - 在详情页接入**互评弹窗**与**举报弹窗**。
  - 开发**⑥ 用户公开信用页**（点击全站任意昵称跳转，清晰展示发单/接单完成数与评价列表）。
  - 开发**⑦ 极简管理员后台页**（前端路由守卫 + 后端强校验；举报工单处理表 + 用户搜索封禁 + 审计操作记录查看）。

> **Slice 3 验收测试（自动化 pytest）**：
> - `T3-1`（互评边界）：对 `OPEN` / `IN_PROGRESS` / `CANCELLED` 任务评价返回 `409`；非当事第三方评价返回 `403`；重复评价返回 `409`；0 评价用户访问公开信用接口不发生除零错误且返回 `good_rate: null`；
> - `T3-2`（举报防炸单）：同 1 人举报 3 次返回 `409` 不触发折叠；3 个刚注册未满 24h 的新号举报仅记录工单不触发自动折叠；3 个达标账号举报后自动置 `AUTO_HIDDEN`、从大厅消失并生成 1 条 `audit_logs`；
> - `T3-3`（管理员权限与封号联动）：普通用户调管理员接口全部 `403`；封禁用户后其旧 JWT 立即失效、其 `OPEN` 任务全部不可见、所有操作在 `audit_logs` 可查；
> - `T3-4`（限流触发）：短时间高频调用发单/登录接口触发 `429 Too Many Requests`。

---

### Slice 4：移动端适配、安全加固与灰度上线（第 21~24 天）

- [ ] **4.1 全 7 页移动端响应式检查与体验打磨**
  - 在 Chrome 移动端模拟器及真机手机浏览器通测全部 7 个页面，重点优化筛选栏折叠、长表单输入、弹窗按钮防误触与冷启动加载态。
- [ ] **4.2 生产安全与性能基线自检**
  - 关闭生产环境 OpenAPI/Swagger 文档外露（或仅限本地开启）；核对精准 CORS 白名单、HTTPS、安全响应头（`X-Content-Type-Options` / `X-Frame-Options`）。
  - 对大厅查询与个人中心高频 SQL 执行 `EXPLAIN`，确认命中联合索引无全表扫描。
- [ ] **4.3 端到端冒烟回归与小范围灰度试跑**
  - 用双账号在生产域名完整走通“发单 → 申请 → 撤回 → 重申 → 选人 → 联系方式解锁 → 完成 → 互评 → 信用更新 → 举报后台处理”。
  - 录入首批种子任务，启用邀请码或小群体链接开展真实玩家灰度试用并收集日志反馈。

---

### Buffer & P1 弹性交付区（第 25~28 天）

> **调度原则**：前 4 天优先消化 Slice 2~4 与灰度内测暴露的缺陷；**仅在 P0 零严重 Bug 时**按需挑做以下 P1 增强项。

- [ ] **P1-1 个人中心补充修改密码与修改昵称界面**（修改密码同步递增 `token_version` 强制其他端下线）
- [ ] **P1-2 管理员游戏/区服字典 Web CRUD 界面**（此前 P0 阶段直接用版本化种子脚本维护）
- [ ] **P1-3 信用计数对账脚本（CLI）**（扫描 `tasks` 与 `reviews` 重算并核对 `users` 冗余计数器，确保最终一致性）
- [ ] **P1-4 邮箱或找回密码流程**（准备扩圈开放公网前再补齐）

---

## 五、V1.1 自动化验收测试总表（CI 必须全绿方可发布）

| 测试层级 | 覆盖范围 | 执行工具 | 触发时机 |
| :--- | :--- | :--- | :--- |
| **迁移完整性测试** | 7 表建表、生成列唯一索引、`utf8mb4`、`upgrade/downgrade` 可逆 | Alembic + MySQL 8.0 | 每次 Push（CI） |
| **状态机与不变式测试** | 全部合法/非法状态跳转、`reopen_count` 上限、完成单数解耦 | `pytest` + 异步测试客户端 | 每次 Push（CI） |
| **安全与越权矩阵测试** | 20 组角色×状态脱敏断言、封号/改密旧 Token 即时失效、管理端 RBAC、正文联系方式正则 | `pytest.mark.parametrize` | 每次 Push（CI） |
| **真并发竞态测试** | 10 路并发选人、选人 vs 撤回跨表 TOCTOU、并发重复申请与重复举报 | `pytest` + `asyncio.gather` | 每次 Push（CI） |
| **E2E 核心链路冒烟** | 浏览器双角色走通核心撮合闭环 + 移动端关键视口检查 | 手动清单 / Playwright | 每个切片收尾 & 上线前 |
