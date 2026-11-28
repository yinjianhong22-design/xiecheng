# 厦门园林植物园公开评论采集器

使用方法见上一级 `README.md`。当前脚本输出 `content,publish_date,platform,spot_name,url` 五列，日期未知时留空；链接可能是景区评论列表页而非单条永久链接。

2026-11-25 携程景点 8625 实测新增 20 条，均有日期和景区页链接，无重复，适老关键词命中 2 条，详见 `output/run_report.json`。日期范围 2026-01-22 至 2026-11-21。此前高德试跑为 `robots_denied`、新增 0 条；其他平台尚未完成真实评论采集验证。

```bash
python main.py --platform ctrip --url "粘贴已核实的携程景区详情页HTTPS地址" --max 50
python -m unittest discover -s . -p "test_*.py" -v
```

`output/raw_comments.csv` 和 `output/aged_related.csv` 均为五列；旧表头转换前保留 `.legacy.bak`。验证码、登录墙、访问限制及 robots 禁止都会停止采集，不绕过。
