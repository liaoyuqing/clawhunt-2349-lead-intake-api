# 留资线索服务端接入接口（Inbound Lead Intake API）

官网预约参观表单、小程序「预约参观 / 咨询入驻」表单和线下活动等渠道的服务端留资接口。
本服务**仅面向服务端调用**，不对浏览器直接开放：每个渠道分配 `channel_key` / `secret`（从环境变量读取），
请求必须携带 HMAC-SHA256 签名。

## 技术栈

- Python 3.11+
- FastAPI
- SQLAlchemy 2
- Alembic（表结构由迁移链建出，见 `migrations/`）
- PostgreSQL 16（本次验证实测服务端版本 **PostgreSQL 16.16**，见 `docs/checks/pg-version.log`）
- 幂等 / 限流：配置 `INBOUND_REDIS_URL` 时使用 Redis，否则使用进程内存储（仅测试与本地单进程）

数据库连接串从环境变量 `INBOUND_DATABASE_URL` 读取，仓库内不保存任何主机、账号或密码。
离线默认值是一个内存 SQLite，仅用于无外部依赖的快速自测；正式与验收验证均在 PostgreSQL 16 上完成。

## 目录结构

```
app/
  main.py               # FastAPI 应用与 POST /api/sales/inbound-leads
  config.py             # 环境变量配置（密钥只从环境变量读取）
  db.py                 # 引擎与会话工厂（表结构可由 Alembic 建出）
  models.py             # Lead / FollowUp / Notification 模型
  schemas.py            # 请求 / 响应模型
  security.py           # HMAC-SHA256 签名与时间戳校验
  stores.py             # 幂等与限流存储（Redis 或进程内）
  services/
    intake.py           # 撞单检测、创建、追加跟进
    assignment.py       # 分配引擎（接口桩，可替换为真实服务）
alembic.ini             # Alembic 配置（连接串不落盘，取自 INBOUND_DATABASE_URL）
migrations/
  env.py                # 读取 INBOUND_DATABASE_URL，target_metadata = Base.metadata
  versions/0001_initial.py  # 建 leads / follow_ups / notifications 三张表
tests/                  # pytest 用例（覆盖四条 AC + 反向对照 + PG 隔离守卫）
docs/checks/            # 机器可读证据与原始日志
scripts/                # 签名示例、证据生成脚本
```

## 安装

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

（Linux/macOS 使用 `.venv/bin/python`。）依赖含 `alembic` 与 `psycopg[binary]`（PostgreSQL 驱动）。

## 数据库迁移（Alembic）

表结构由 Alembic 迁移链建出，不使用 `create_all`。连接串从环境变量读取，不写入 `alembic.ini`：

```
# 将 INBOUND_DATABASE_URL 指向 PostgreSQL 16 实例后：
set INBOUND_DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:<port>/<db>
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m alembic current      # 应显示 0001_initial (head)
```

迁移覆盖 `leads`、`follow_ups`、`notifications` 三张表，字段与 `app/models.py` 一一对应。
服务启动时可用 `INBOUND_DB_AUTO_INIT=none` 关闭建表，改为依赖迁移链（PostgreSQL 验证即如此）。

## 运行

密钥只从环境变量读取，示例（示例值请替换为真实渠道密钥）：

```
INBOUND_CHANNELS_JSON={"website-hk":"<你的secret>"} \
INBOUND_DATABASE_URL=sqlite:///./inbound_leads.db \
uvicorn app.main:app --port 8000
```

启动后健康检查见 `GET /healthz`。生产环境将 `INBOUND_DATABASE_URL` 指向 PostgreSQL，
并设置 `INBOUND_REDIS_URL` 以使用 Redis 存储幂等与限流状态。

## 测试

测试的数据库由 `INBOUND_DATABASE_URL` 决定：不设置时为内存 SQLite（离线自测），设置成 PostgreSQL URL 时整套用例跑在 PostgreSQL 16 上（表结构由迁移链创建，每个用例前截断三张业务表）。

```
# 方式一：PostgreSQL 16（与验收验证一致）
set INBOUND_DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:<port>/<db>
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m pytest -v

# 方式二：离线 SQLite（无外部依赖）
.venv/Scripts/python -m pytest -v
```

反向对照（关闭幂等层，AC2 用例预期变红）：

```
set INBOUND_DATABASE_URL=postgresql+psycopg://<user>:<pass>@<host>:<port>/<db>
set INBOUND_TEST_REVERSE=1 && .venv/Scripts/python -m pytest tests/test_reverse_control.py -v
```

预期：常规套件全绿（PostgreSQL 16 上 13 passed / 1 skipped）；反向对照用例在关闭幂等后按设计失败。
真实测试数字与原始输出见 `docs/checks/`：

- `pg-version.log`：服务端 `select version()` 与三张表列结构
- `alembic-upgrade.log` / `alembic-current.log`：迁移执行与版本
- `pytest-pg16.log`：PostgreSQL 16 上的完整用例输出
- `pytest-reverse-pg16.log`：PostgreSQL 16 上的反向对照（预期失败）
- `gen-checks-pg16.log` / `ac-states.log`：四条 AC 的机读证据
- `pg-schema-isolation.log`：共享实例其它表未被改动的对照

## 签名计算

签名串 = `HMAC_SHA256(secret, timestamp + raw_body)`，hex 小写。
请求头：`X-Channel-Key`、`X-Timestamp`（unix 秒）、`X-Signature`、`X-Request-Id`。
时间戳与服务器时间偏差超过 300 秒返回 401。签名示例见 `scripts/sign_example.py` 与 `docs/channel-integration.md`。

## 对接点（外部依赖以桩实现）

- 分配引擎：`app/services/assignment.py` 的 `assign_owner()` 为确定性桩，
  生产替换为销售工作台的分配服务（HTTP 调用）。
- 撞单检测：`app/services/intake.py` 的 `detect_collision()` 基于 `contact_mobile_hash`
  与线索归属判定 strong / pool / none。

## 在 PostgreSQL 16 上运行说明

本次交付的验证在 PostgreSQL 16 上进行（服务端 `select version()` = PostgreSQL 16.16）。
为避免影响同一实例上其它工单的库，验证使用一个独立数据库（`clawhunt2349`），迁移只创建本单的
`leads` / `follow_ups` / `notifications` 三张表；共享默认库 `dazi_test16` 的 19 张表在验证前后保持不变
（见 `docs/checks/pg-schema-isolation.log`）。迁移与运行均只读取 `INBOUND_DATABASE_URL`，不写死任何连接串。