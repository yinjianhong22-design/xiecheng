# 厦门园林植物园公开评论采集器

输出仅有 `content,publish_date,platform,spot_name,url` 五列，不采集昵称、评分或点赞数。正文不主动截断；日期缺失时留空，不推测年份。

## 安装与运行

```bash
python -m pip install -r botanical_scraper/requirements.txt
python botanical_scraper/main.py --help
```

默认使用本机 Chrome 或 Edge；没有浏览器时可执行 `python -m playwright install chromium`，运行时加 `--browser chromium`。

从平台浏览器地址栏复制厦门园林植物园的真实详情页地址，再运行：

```bash
python botanical_scraper/main.py --platform ctrip --url "粘贴携程景区详情页HTTPS地址" --max 50
python botanical_scraper/main.py --platform mafengwo --url "粘贴马蜂窝景区详情页HTTPS地址" --max 50
python botanical_scraper/main.py --platform baidu_map --url "粘贴百度地图景区详情页HTTPS地址" --max 50
python botanical_scraper/main.py --platform amap --url "粘贴高德地图景区详情页HTTPS地址" --max 50
```

携程地址形如 `/sight/城市标识/景点数字ID.html`。原代码中的携程城市列表地址与马蜂窝景点 ID 未经核实，已经移除，不再默认采集错误地点。

多平台可自行创建 `targets.json`，值替换为真实 HTTPS 地址：

```json
{
  "ctrip": "粘贴携程景区详情页HTTPS地址",
  "mafengwo": "粘贴马蜂窝景区详情页HTTPS地址",
  "baidu_map": "粘贴百度地图景区详情页HTTPS地址"
}
```

```bash
python botanical_scraper/main.py --targets targets.json --max 100
```

## 按城市发现携程植物园链接

```bash
# 先小范围试搜，每城市默认一页
python botanical_scraper/discover_ctrip.py --cities 杭州 武汉 --pages 1

# 不传城市时使用脚本内置的省会及旅游城市列表
python botanical_scraper/discover_ctrip.py

# 城市文件：UTF-8，每行一个城市，支持 # 注释；与 --cities 合并去重
python botanical_scraper/discover_ctrip.py --cities-file cities.txt --pages 2
```

输出 `botanical_scraper/output/ctrip_botanical_links.csv` 和同名 `.report.json`，与评论五字段 CSV 分开。搜索词为 `site:ctrip.com 城市 植物园`，默认使用必应；仅接受携程景区详情路径，排除酒店、图片、产品和城市列表页。默认排除标题明确标识的园内子景点，加 `--include-subspots` 可保留并标记。

候选字段为城市、标题、标准化详情链接、搜索中实际出现的来源链接、搜索页、搜索词、范围和核验状态。重跑按城市及标准化 URL 去重；结果为 `candidate_unverified`，移动页转换出的桌面地址未验证，不能直接视作正确园区。搜索每次间隔默认 5–7 秒，遇验证码或限流停止，不绕过。搜索结果会变动，不保证覆盖所有植物园。

2026-11-25 独立脚本试跑杭州、武汉，各保存 1 条主园区候选；25 项本地测试通过。现有 `main.py` 仍只支持厦门园林植物园，不能直接拿其他城市链接批量采集，否则景区名会错误；跨城市评论采集需要后续单独改造。

## 字段与可追溯性

| 字段 | 规则 |
|---|---|
| `content` | 评论正文全文，保留换行；先尝试展开全文，无法展开的明确折叠评论跳过 |
| `publish_date` | 仅保存明确年月日，标准化为 YYYY-MM-DD；相对日期、缺少年份和无日期均留空 |
| `platform` | ctrip / mafengwo / baidu_map / amap / dianping |
| `spot_name` | 固定为厦门园林植物园，采集前检查页面景区标题 |
| `url` | 优先同平台评论链接，否则保存所在景区评论列表页；不拼接未经核实的永久链接 |

列表页链接不保证一次定位某条评论；用于答辩前必须人工抽查。不能从无日期评论推断“当前问题”，也不能把零条输出的平台写成多源验证成功。旧 CSV 可读取，缺失日期和链接留空；首次转换表头会保留 `.csv.legacy.bak` 备份。

## 实现与限制

- 参考 [CtripSpider](https://github.com/aglorice/CtripSpider.git) 中 `getCommentCollapseList` 的 `result.items`、`content`、`publishTypeTag` 字段；仅解析当前景点页面正常加载的评论响应，不生成签名或伪造凭据。
- 参考 [MediaCrawler](https://github.com/NanmiCoder/MediaCrawler.git) 的分平台采集、浏览器页面与存储分离思路；它没有携程、马蜂窝或地图适配器。本项目没有复制其 stealth、代理轮换、签名或登录代码。
- 马蜂窝、地图、大众点评使用独立的正文、卡片、日期、评论链接选择器，集中在 `botanical_scraper/config.py`；尚未证明这些选择器适配当前线上页面，页面变化时需实测调整。
- 自动采集先检查 robots.txt；不可读取或明确禁止时停止。仍需遵守平台条款及研究用途限制，robots 允许不等于法律或平台授权。
- 验证码、登录墙、403/429/430 风控会停止；不绕过。请求间隔至少 3–5 秒，并尊重 robots 声明的更长间隔；单平台每日最多 2000 条，大众点评最多 500 条。
- 已保存正文按平台、景区、正文去重；重跑重新加载页面，不声称恢复精确页码。连续三轮无新正文只表示当前未见更多内容，不代表全量。

## 输出

- `botanical_scraper/output/raw_comments.csv`：五字段全量 CSV，UTF-8 BOM，可用 Excel 打开。
- `botanical_scraper/output/aged_related.csv`：适老关键词命中子集，同样五列。
- `botanical_scraper/output/checkpoint.json`：当日条数与平台状态。
- `botanical_scraper/output/run_report.json`：运行结果、日期和链接覆盖数；不再自动覆盖 README。

## 2026-11-25 本次验证结果

16 项本地测试通过。用户提供携程景点 8625 后，使用无追踪参数的地址 https://you.ctrip.com/sight/xiamen21/8625.html 成功限量采集 20 条不重复评论，20 条均带日期，日期范围 2026-01-22 至 2026-11-21，适老关键词命中 2 条；原文链接为景区页而非单条永久链接。本次运行报告见 `output/run_report.json`。此前高德试跑新增 0 条，状态 `robots_denied`；马蜂窝和百度地图的 robots.txt 对本采集器也返回禁止，未继续抓取。多平台在线采集仍未完成，不保证产出条数。

## 本地验证

```bash
python -m unittest discover -s botanical_scraper -p "test_*.py" -v
```

测试包括五列 CSV、长正文、旧格式迁移、日期、携程响应、真实浏览器本地测试页面的全文展开与链接归属。测试页面数据不会写入研究 CSV；本地测试通过不等于线上成功采集。
