# 厦门园林植物园公开评论采集器 — 设计文档

**日期：** 2026-11-25
**状态：** 待审批

---

## 1. 目标与背景

**目的：** 采集厦门园林植物园在主流旅游平台上的公开用户评论，筛选出"适老化"相关反馈，为景区适老化改造提供数据支撑。

**成功标准：**
- 原始评论 ≥ 1500 条（跨平台合计）
- 适老相关评论 ≥ 300 条（按关键词过滤）
- 数据落地为 `raw_comments.csv` + `aged_related.csv`（utf-8-sig）
- 断点续爬：进程中断后可从上次位置继续，不重复采集

---

## 2. 采集范围

| 优先级 | 平台 | 方法 | 说明 |
|--------|------|------|------|
| P0 | 携程 (ctrip.com) | HTTP + JSON API | 评论接口相对开放 |
| P0 | 马蜂窝 (mafengwo.cn) | HTTP + HTML/JSON | 部分页面服务端渲染 |
| P0 | 百度地图 (map.baidu.com) | Playwright 浏览器 | 评论走 AJAX，需浏览器环境 |
| P0 | 高德地图 (amap.com) | Playwright 浏览器 | 同上 |
| P1 | 大众点评 (dianping.com) | HTTP 小量采集 | 不解字体加密，只取明文可见内容 |
| P2 | 小红书 (xiaohongshu.com) | 不采集 | 仅人工，不做 x-s 逆向 |

---

## 3. 技术方案（已选定：混合路线）

### 考虑过的三条路线

| 路线 | 优点 | 缺点 |
|------|------|------|
| A. 纯 HTTP (requests) | 轻量、快、好维护 | 百度/高德评论接口有反爬，纯 requests 拿不到完整数据 |
| B. 纯 Playwright | 对付反爬效果最好，能拿全量公开评论 | 慢（每条 2-4s）、资源重、代码量大 |
| **C. 混合（已选）** | 携程/马蜂窝用 HTTP 快速抓，百度/高德用 Playwright 补全 | 代码分两套逻辑，复杂度居中 |

**选择理由：** 携程和马蜂窝的评论 JSON 接口在正常请求头下可达，用 requests 性价比高；百度/高德有 JS 渲染和参数签名，必须浏览器环境。混合路线在覆盖度和效率之间取得平衡。

---

## 4. 核心设计决策

### 4.1 采集字段

每条评论输出以下 9 个字段：

```
platform        平台名（ctrip / mafengwo / baidu_map / amap / dianping）
spot_name       景区名（固定"厦门园林植物园"）
content         评论全文
publish_date    发布日期（YYYY-MM-DD）
score           评分（数字，无则留空）
like_count      点赞数（整数，无则 0）
user_nick_hash  用户昵称的 SHA-256 哈希前 16 位（脱敏）
url             评论页 URL
crawl_time      采集时间（YYYY-MM-DD HH:MM:SS）
```

### 4.2 脱敏规则

`user_nick_hash = sha256(原始昵称).hexdigest()[:16]`，仅保留哈希，不存原始昵称。

### 4.3 反爬与合规

- 请求间隔 **3-5 秒随机**（`random.uniform(3, 5)`）
- 单平台单日 **≤ 2000 条**
- 遇 **HTTP 403 / 429 / 验证码 / 风控拦截** → 立即停止该平台，记录日志
- **不绕**登录墙、验证码、签名校验
- **不解**大众点评字体加密、小红书 x-s 签名
- 只采**公开可见**的评论内容

### 4.4 翻页策略

- **HTTP 平台（携程/马蜂窝）：** 构造分页 URL 或 POST 参数，循环翻页直到 `len(comments) < page_size` 或达到限流
- **Playwright 平台（百度/高德）：** 滚动/点击"加载更多"按钮，直到按钮消失或达到限流
- 每次翻页间隔 3-5 秒随机

### 4.5 断点续爬

- 采集进度存入 `checkpoint.json`
- 结构：`{ "ctrip": {"last_page": 5, "collected": 320}, ... }`
- 启动时读取 checkpoint，跳过已完成页码
- 评论去重：`set(f"{platform}:{content}")`，内存 + 已写入 CSV 均做去重
- 同一评论内容跨平台不去重（平台前缀不同）

### 4.6 关键词筛选

全量抓完后，对 `raw_comments.csv` 做关键词匹配：

```
老人、爸妈、父母、带父母、老年、轮椅、无障碍、看不清、字太小、
走不动、台阶多、找不到路、不会预约、不会操作、手机买票、人工窗口
```

匹配到任意关键词 → 进入 `aged_related.csv`，新增 `match_keyword` 列记录命中的关键词（多个用 `|` 分隔）。

### 4.7 输出

| 文件 | 编码 | 说明 |
|------|------|------|
| `raw_comments.csv` | utf-8-sig | 全量评论，9 字段 |
| `aged_related.csv` | utf-8-sig | 适老相关，10 字段（含 match_keyword） |
| `checkpoint.json` | utf-8 | 断点续爬进度 |
| `README.md` | utf-8 | 各平台条数 + 遇到的限制说明 |

---

## 5. 代码结构

```
botanical_scraper/
├── main.py              # 入口：命令行调度
├── config.py            # 平台配置、关键词列表、限流参数
├── models.py            # Comment 数据类 + CSV 写入器
├── checkpoint.py        # 断点续爬读写
├── dedup.py             # 去重逻辑
├── filter.py            # 关键词筛选
├── platforms/
│   ├── base.py          # 抽象基类
│   ├── ctrip.py         # 携程 HTTP 采集
│   ├── mafengwo.py      # 马蜂窝 HTTP 采集
│   ├── baidu_map.py     # 百度地图 Playwright 采集
│   ├── amap.py          # 高德地图 Playwright 采集
│   └── dianping.py      # 大众点评 HTTP 小量采集
└── output/
    ├── raw_comments.csv
    ├── aged_related.csv
    └── checkpoint.json
```

### 依赖

```
requests
playwright
```

---

## 6. 非目标 / 不做的事

- 不采集小红书（仅人工）
- 不解字体加密（大众点评）
- 不做 x-s 签名逆向
- 不绕验证码/登录墙
- 不做数据清洗/分析（只做采集和关键词筛选）

---

## 7. 待实现者决策的细节

以下属于实现层面，不影响整体架构：

1. **具体 API 端点：** 各平台的评论接口 URL、请求头、参数——需要实现时调试确认
2. **Playwright 等待策略：** 元素选择器、超时时间、加载等待逻辑
3. **错误恢复细节：** 网络超时重试次数（建议 2 次）、异常日志格式
4. **大评论截断：** content 字段是否截断（建议不截断，保留全文）

---

**请审批此设计文档，审批后我将编写详细实现计划。**
