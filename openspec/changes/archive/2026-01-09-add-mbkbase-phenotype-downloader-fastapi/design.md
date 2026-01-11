## Context
目标页面为 MBKBase 指定 trait 的分页表格，需要跨域抓取并在页面端触发下载。

## Goals / Non-Goals
- Goals: 提供单页工具，通过 FastAPI 代理抓取所有分页数据并导出 xlsx。
- Non-Goals: 不做账号体系、不做历史记录管理、不做通用爬虫平台。

## Decisions
- Decision: 使用 FastAPI 作为代理层处理跨域与分页抓取，前端仅负责触发与下载。
- Decision: 下载格式固定为 xlsx，列头与表格一致。
- Alternatives considered: 浏览器端直抓取（受跨域限制），命令行脚本（不符合需求）。

## Pagination Fetch Logic
1) 请求首个分页页面，定位表格 `#Germ_table`，解析表头与首屏数据行。
2) 解析分页控件 `#Germ_table_paginate`，读取最大页码（例如 `... 8011`），确定总页数。
3) 按页循环请求每一页，范围从第 1 页到最大页（包含最大页），使用分页参数获取对应页面的 HTML，解析 `#Germ_table tbody tr` 并追加行数据。
4) 每行字段与表头一一对应：`Source`、`Source Acc`、`Germplasm`、`Status`、`Variety Group`、`Origin`、`Trait value`。
5) 使用固定并发/间隔控制抓取速度，避免触发限流。
6) 汇总所有行后生成 xlsx 并返回下载。

## Risks / Trade-offs
- 目标站点分页或字段结构变更会导致解析失败 → 采用选择器配置化与错误提示。
- 请求频率过高可能触发限流 → 控制并发与间隔。

## Migration Plan
无需迁移。

## Open Questions
- 页面部署位置与访问权限。
- 是否需要表格筛选项（当前固定 trait 页面）。
