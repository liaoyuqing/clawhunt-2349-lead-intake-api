# 留资线索服务端接入接口（Inbound Lead Intake API）

官网预约参观表单、小程序「预约参观 / 咨询入驻」表单和线下活动等渠道的服务端留资接口。
本服务**仅面向服务端调用**，不对浏览器直接开放：每个渠道分配 `channel_key` / `secret`（从环境变量读取），
请求必须携带 HMAC-SHA256 签名。

## 技术栈

- Python 3.11+
- FastAPI
- SQLAlchemy 2（默认 SQLite，可配置为 PostgreSQL）
- 幂等 / 限流：配置 `INBOUND_REDIS_URL` 时使用 Redis，否则使用进程内存储（仅测试与本地单进程）

## 目录结构

```
app/
  main.py               # FastAPI 应用与 POST /api/sales/inbound-leads
  config.py             # 环境变量配置（密钥只从环境变量读取）
  db.py                 # 引擎与会话工厂
  models.py             # Lead / FollowUp / Notification 模型
  schemas.py            # 请求 / 响应模型
  security.py           # HMAC-SHA256 签名与时间戳校验
  stores.py             # 幂等与限流存储（Redis 或进程内）
  services/
    intake.py           # 撞单检测、创建、追加跟进
    assignment.py       # 分配引擎（接口桩，可替换为真实服务）
tests/                  # pytest 用例（覆盖四条 AC + 反向对照）
docs/checks/            # 机器可读证据与原始日志
scripts/                # 签名示例、证据生成脚本
```

## 安装

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

（Linux/macOS 使用 `.venv/bin/python`。）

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

```
.venv/Scripts/python -m pytest -v
```

反向对照（关闭幂等层，AC2 用例预期变红）：

```
set INBOUND_TEST_REVERSE=1 && .venv/Scripts/python -m pytest tests/test_reverse_control.py -v
```

预期：常规套件全绿；反向对照用例在关闭幂等后失败。真实测试数字见 `docs/checks/`。

## 签名计算

签名串 = `HMAC_SHA256(secret, timestamp + raw_body)`，hex 小写。
请求头：`X-Channel-Key`、`X-Timestamp`（unix 秒）、`X-Signature`、`X-Request-Id`。
时间戳与服务器时间偏差超过 300 秒返回 401。签名示例见 `scripts/sign_example.py` 与 `docs/channel-integration.md`。

## 对接点（外部依赖以桩实现）

- 分配引擎：`app/services/assignment.py` 的 `assign_owner()` 为确定性桩，
  生产替换为销售工作台的分配服务（HTTP 调用）。
- 撞单检测：`app/services/intake.py` 的 `detect_collision()` 基于 `contact_mobile_hash`
  与线索归属判定 strong / pool / none。
