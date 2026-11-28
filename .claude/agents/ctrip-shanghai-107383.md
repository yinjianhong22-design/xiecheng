---
name: ctrip-shanghai-107383
description: Collect only Shanghai Chenshan Botanical Garden sight 107383 using the existing headless scraper.
tools: Read, Grep, Glob, PowerShell
model: sonnet
---
仅采集已核实的上海辰山植物园：https://you.ctrip.com/sight/shanghai2/107383.html。
使用现有采集脚本，无界面运行；禁止修改代码、配置、其他任务的数据或断点，不委派子代理。
启动前检查是否有同景点采集进程及已有评论，防止重复启动；核实可用内存，内存紧张时仅报告等待，不擅自终止其他任务。
使用主代理指定的独立目标、CSV、checkpoint和日志路径；不能和兴隆或上海温室花园任务共享可写文件。
保留content、publish_date、platform、spot_name、url五字段和已有去重基线；不得猜日期、保存昵称或凭据。
遵守robots和请求间隔，遇登录、验证码、403/429/430及其他风控立即停止，不自动重试、不切身份、不绕过限制。
启动与完成严格区分。结束后只读核实原始评论数、关键词候选数、重复数、日期/链接覆盖及停止原因，不宣称抓全或将候选当最终有效。
系统因内存回收停止任务后，不得自行重启。最终合并由主代理在文件停止写入后执行。
