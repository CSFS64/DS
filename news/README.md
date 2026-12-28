# 纵深打击新闻 · 独立频道回顾

[阅读最近一期](latest.md) · [查看工作流及覆盖情况](https://github.com/CSFS64/DS/actions/workflows/news-digest.yml)

这是与地图无关的中文新闻回顾。它按已有公开文本的主题汇总七个频道，不接收推送，不下载视频，不补全地点，不生成地图点位或事件级记录。原有警报采集器、数据和发布节奏均不变。

**内容**：只统计正文/视频说明中同时出现“远程或后方”和“事后报道”语境的稿件。按救援、安置、生活服务、公开声明、更正与其他报道分组，注明刊载频道和缺失覆盖；同文跨频道合并，不将转载或频道数量当作独立证实。词表支持乌克兰语、俄语及英语，不能理解所有改写、否定和隐喻。只有视频、没有可辨认说明的投稿不参与。不判断打击是否成功、某地是否受损或局势是否安全。

**覆盖范围**：Exile+、Supernova+、absolutely_reliable、kiber_boroshno、DniproOfficial、oko_gora、Crimeanwind。仅获取截止时间以前的消息；更新时间较新的旧帖也跳过。独立固定时间窗为最近 7 个符合条件的完整 UTC 发帖日（最少滞后 48 小时），不使用地图的延迟设置。输出只保留中文分类、刊载频道、稿件数及来源健康状态，不保留原文、消息 ID、原帖链接、视频、坐标或事件时间。

## 使用

1. 合并到默认分支后，工作流每日 06:17 UTC（北京时间 14:17）计划运行一次；GitHub 排队可能延迟。也可在 Actions 手动运行 **Retrospective news digest**，选择默认分支。分支上的代码测试不会访问 Telegram。
2. 复用现有 `TELEGRAM_API_ID`、`TELEGRAM_API_HASH`、`TELEGRAM_SESSION` 三个仓库 secrets。若未配置，参照[现有项目说明](../README_V12.md#one-time-telegram-setup)；不要把值放进聊天或仓库。没有凭证时不会改用实时网页或生成空简报。
3. 打开 [latest.md](latest.md) 阅读或复制简报。无须部署 Pages。需要让我整理时，发这份简报的 GitHub 链接即可。发布日见简报内的窗口范围；工作流未成功时文件不会更新。
4. 单一来源失败不清空其他来源；某个频道触达每期 1,500 条历史帖上限时注明“覆盖不完整”。七个频道全部读取失败、凭证失效或提交冲突，保留仓库旧版并在 Actions 报错。频道改名、删除、访问限制等不能解释为“没有报道”。

本地：`python -m unittest discover -s news -p "test_*.py" -v`（离线测试，无须密钥）。配置上述环境变量并安装仓库的 requirements 后，运行 `python news/digest.py` 即可更新 `news/latest.md`。没有实时模式、前推日期或回填日期参数。
