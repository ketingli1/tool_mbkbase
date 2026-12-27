## Context
两张表使用同一个接口，只有级别参数不同：

`/phenotype/rice/getValue/{Germ|Sample}/{pkey}/{subkey}/json?draw=&start=&length=`

一次页面请求得到的 `pkey` / `subkey` 可同时用于两个级别。

2026-12-27 实测记录数：

| 性状 | 页面 Germ | 接口 Germ | 页面 Sample | 接口 Sample |
|------|-----------|-----------|-------------|-------------|
| PH   | 8895   | 8895   | 6689 | 6689 |
| GL   | 132759 | 132759 | 6241 | 6241 |
| PL   | 75     | 75     | 1939 | 1939 |
| LBL  | 96130  | 96130  | **0** | **2849** |
| SD   | 0      | 0      | **0** | **97** |
| FLL  | 0      | 0      | 0    | 0 |

没有数据时，接口正常返回 `recordsTotal: "0"` 和空的 `data`。

## Goals / Non-Goals
- Goals: 两个级别都下载；各出一份文件；没有数据时明确提示。
- Non-Goals: 批量下载多个性状、支持水稻以外的物种、任务持久化、临时文件清理、修改默认网址。

## Decisions
- Decision: 是否有数据以接口的 `recordsTotal` 为准，不看页面上的 Level-I / Level-II 计数。LBL 和 SD 的页面计数为 0，但接口有数据，以页面为准会漏数据。
- Decision: 一个任务内先抓 Germplasm，再抓 Sample，沿用每页 10000 条、间隔 0.2 秒，不增加对目标站的并发。
- Decision: 表头按级别固定，与网站一致：
  - Germplasm: `Source`, `Source Acc`, `Germplasm`, `Status`, `Variety Group`, `Origin`, `Trait value`
  - Sample: `Project`, `Sample ID`, `Germplasm`, `Plant Year`, `Plantation`, `Design`, `Trait value`
- Decision: 多值单元格沿用现有写法，用 `, ` 连接。例如 Sample 的年份 `[2013, 2014]` 和数值 `[96, 87.6]` 分别写成 `2013, 2014` 和 `96, 87.6`，顺序不变，不拆行。
- Decision: 每个级别单独记录状态：`pending`、`running`、`done`、`empty`、`error`。两个级别都结束后，任务结束。
- Decision: 完成后前端自动下载已有的文件，并在页面上保留各文件的下载链接，以防浏览器拦截连续下载。
- Decision: 文件名中的性状名取自页面的 `pkey`，替换掉文件名不允许的字符。

## Approaches
- 选用：一个任务，两份 xlsx。用户点一次即可，且能分别显示各级别的结果。
- 未选：打包成一个 zip。只触发一次下载，但需要解压，且不是直接得到两份文件。
- 未选：前端为每个级别各建一个任务。后端改动小，但会重复请求页面，并同时向目标站发请求。

## Risks / Trade-offs
- 浏览器首次可能询问是否允许下载多个文件 → 页面保留下载链接。
- 页面计数与接口不一致时，用户可能疑惑 → 页面显示实际下载条数。

## Migration Plan
无数据迁移。前后端在同一仓库，一起更新即可。
