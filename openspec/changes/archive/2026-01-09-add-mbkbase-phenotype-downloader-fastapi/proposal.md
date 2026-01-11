# Change: Add MBKBase phenotype downloader web tool (FastAPI)

## Why
需要一个可视化工具抓取 MBKBase 指定页面的分页表格数据并导出为 Excel，解决跨域与批量下载问题，且本地可直接运行。

## What Changes
- 新增单页 Web 工具，包含前端页面与 FastAPI 代理接口
- 前端支持输入/确认目标页面与导出 xlsx
- FastAPI 侧负责抓取分页表格并返回汇总数据

## Impact
- Affected specs: phenotype-download
- Affected code: 新增前端页面、FastAPI 代理接口、抓取与导出逻辑
