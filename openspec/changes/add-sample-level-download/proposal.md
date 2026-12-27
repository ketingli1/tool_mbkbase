# Change: 同时下载 Germplasm Level 与 Sample Level，各出一份文件

## Why
MBKBase 性状页面有两张表：Germplasm Level 和 Sample Level。现有工具只下载 Germplasm Level，拿不到 Sample Level 的数据。

## What Changes
- 一次下载任务依次抓取 Germplasm Level 和 Sample Level
- 有数据的级别各生成一份 xlsx，没有数据的级别不生成文件，并在页面上说明
- 文件名带性状名和级别，例如 `PH_Germplasm.xlsx`、`PH_Sample.xlsx`
- 一个级别抓取失败时，另一个级别的文件仍可下载
- **BREAKING** 结果接口由 `/api/result/{job_id}` 改为 `/api/result/{job_id}/{level}`，状态接口改为按级别返回（目前仅自带前端页面使用）

## Impact
- Affected specs: phenotype-download
- Affected code: `app/main.py`、`static/index.html`、`README.md`，新增 `tests/`
