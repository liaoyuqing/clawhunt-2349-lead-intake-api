# 渠道方对接说明

## 一、基本信息

- 接口：`POST /api/sales/inbound-leads`
- Content-Type：`application/json`
- 仅服务端调用，不对浏览器开放。

## 二、请求头

| 头 | 说明 |
| --- | --- |
| X-Channel-Key | 渠道标识，例如 `website-hk` |
| X-Timestamp | 当前 unix 秒级时间戳 |
| X-Signature | HMAC-SHA256 签名，hex 小写 |
| X-Request-Id | 幂等键，24h 内重复提交返回首次结果 |

## 三、签名算法

1. 取原始请求体字节 `body`（与发送的完全一致）。
2. 计算 `signature = HMAC_SHA256(secret, str(timestamp) + body)`。
3. 将签名 hex（小写）放入 `X-Signature`。

示例（Python）：

```python
import hmac, hashlib, json, time
secret = "replace-with-channel-secret"
body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
ts = str(int(time.time()))
sig = hmac.new(secret.encode(), ts.encode() + body, hashlib.sha256).hexdigest()
```

## 四、请求体字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| channel | 是 | website_form / mini_program / event |
| company_name | 是 | 企业名称 |
| contact_name | 是 | 联系人 |
| contact_mobile | 是 | 手机号（用于撞单与限流） |
| consent_at | 是 | 隐私授权时间戳字符串，缺失返回 422 |
| intent_space_type | 否 | 意向空间类型 |
| intent_seats | 否 | 意向工位数 |
| expected_visit_date | 否 | 期望参观日期 |
| utm_source | 否 | 渠道来源 |
| utm_campaign | 否 | 渠道活动 |

## 五、响应

- 成功：`{"lead_ref": "LD...."}`，只返回线索对外编号，不返回内部 id。
- 401：签名错误或时间戳偏差超过 300 秒。
- 422：缺少 consent_at 或字段校验失败。
- 429：同一手机号 24 小时内超过 3 次提交。
