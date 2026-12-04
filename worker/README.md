# 下载限流服务（Cloudflare Worker + D1）

本目录用于给 GitHub Pages 的“技术标准检索”和“法律法规检索”提供统一下载限流与私有日志能力。

## 规则

- 技术标准 + 法律法规共用一个额度。
- 同一访问来源在滚动 24 小时内最多下载 5 个文件。
- 达到上限后返回 HTTP 429 与提示：`今天下载次数已达上限，请稍后再试。`
- 真实下载地址仅在服务端判断允许后返回。
- 仅允许下载本仓库及旧仓库的 GitHub 文件地址（`raw.githubusercontent.com` / `github.com`），拒绝其他外链。
- 日志保存在 Cloudflare D1 中，不写入公开 GitHub 仓库；仅保留最近 30 天，超过自动清理。

## 环境变量与绑定

| 名称 | 类型 | 说明 |
| --- | --- | --- |
| `DB` | D1 绑定 | 数据库连接，绑定名必须为 `DB` |
| `VISITOR_SALT` | Secret | 访客标识盐值，禁止提交到仓库 |
| `ADMIN_TOKEN` | Secret | 管理接口令牌，禁止提交到仓库 |

未绑定 `DB` 或未设置 `VISITOR_SALT` 时，服务返回 500 并提示配置缺失。

## 日志与隐私设计

服务端不保存原始 IP。Worker 使用 `CF-Connecting-IP`（或 `X-Forwarded-For`）与私密 `VISITOR_SALT` 生成 SHA-256 访客标识，仅记录：匿名访客标识、下载时间、资料类型、资料名称、文件 URL 哈希。

匿名访客标识只能用于限流和安全审计，不能识别真实姓名。若未来需要知道具体是谁下载，必须增加登录/账号体系，并重新评估个人信息处理规则。

## 部署步骤

1. 在 Cloudflare 创建 D1 数据库，例如 `natural-resources-downloads`。
2. 用 `schema.sql` 初始化数据库。
3. 复制 `wrangler.toml.example` 为本地 `wrangler.toml`，填写 D1 `database_id`。不要把真实 `wrangler.toml`、密钥或数据库导出提交到公开仓库。
4. 设置两个 Secret：`VISITOR_SALT`、`ADMIN_TOKEN`。
5. 部署 Worker，得到形如 `https://natural-resources-download-gate.<account>.workers.dev` 的地址。
6. 将该地址写入 `docs/index.html` 和 `docs/laws.html` 的 `GATEWAY_BASE`，页面即可显示全站共享的“今日剩余下载次数：x / 5”，并由 Worker 强制执行限流。

## CORS 与来源限制

允许的来源（`Origin`）为：

- `https://zhangyhrs.github.io`（旧站点）
- `https://1horse0011.github.io`（当前站点）

未在列表中的来源统一回退为第一个白名单来源；接口不做凭据共享（不使用 Cookie）。

## API

### GET /

返回服务名称、版本、限流额度与统计来源。

### GET /status

返回当前访问来源的 `limit`、`used`、`remaining`、`reset_at`。

### GET /stats?file_type=技术标准|法律法规

按资料类型统计各文件成功下载次数（来自 D1），`file_type` 省略时返回全部。返回示例：

```json
{
  "ok": true,
  "source": "D1",
  "items": [
    { "file_type": "技术标准", "file_name": "GB/T 18314-2024 全球定位系统（GPS）测量规范", "downloads": 12 }
  ]
}
```

### POST /download

请求体：

```json
{
  "url": "https://raw.githubusercontent.com/1horse0011/Natural-Resources-Policy-Library/main/...",
  "file_name": "GB/T 18314-2024 全球定位系统（GPS）测量规范",
  "file_type": "技术标准"
}
```

允许时返回最新额度与真实下载地址；超限时返回 HTTP 429（`limited: true`）；地址不在允许范围时返回 HTTP 403。

### GET /admin/logs?limit=100

仅管理员可访问，需携带 `Authorization: Bearer <ADMIN_TOKEN>`。`limit` 取值 1–500，默认 100。日志默认不公开。
