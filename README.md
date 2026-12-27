# MBKBase 表型下载器

在本地启动一个网页，输入 [MBKBase](https://www.mbkbase.org) 的水稻性状页面网址，把页面里 Germplasm Level 和 Sample Level 两张表的全部数据分别导出成 Excel（xlsx）。

## 启动

需要 Python 3.11 或更高版本，并能访问 mbkbase.org。用 `python3 --version` 查看版本。

以下命令都在**项目根目录**（`README.md` 所在的目录）执行。

### 第一次使用：安装

1. 创建虚拟环境：

   ```bash
   python3 -m venv .venv
   ```

2. 激活虚拟环境：

   ```bash
   source .venv/bin/activate
   ```

   Windows PowerShell 用 `.venv\Scripts\Activate.ps1`。

3. 安装依赖：

   ```bash
   pip install -r requirements.txt
   ```

### 每次使用：启动

1. 激活虚拟环境（刚装完、还在同一个终端里可以跳过）：

   ```bash
   source .venv/bin/activate
   ```

2. 启动服务：

   ```bash
   uvicorn app.main:app
   ```

   看到 `Uvicorn running on http://127.0.0.1:8000` 就是启动成功了。使用期间不要关闭这个终端。

3. 用浏览器打开 <http://127.0.0.1:8000>。

用完后，在终端按 `Ctrl+C` 停止服务。

## 下载数据

1. 在"目标页面"里填性状页面的网址。默认是 LBL，下载其他性状时改掉最后一段即可，例如株高 PH：

   ```text
   https://www.mbkbase.org/rice/phenotype/byTraitName/Germ/PH
   ```

2. 点"下载 xlsx"，页面会分别显示两个级别的进度。
3. 完成后浏览器自动下载文件，例如 `PH_Germplasm.xlsx` 和 `PH_Sample.xlsx`。如果没有自动下载，点页面上的文件名。

说明：

- 没有数据的级别不出文件，页面会显示"没有数据"。
- 有没有数据以网站接口返回的条数为准。有些性状在网站页面上显示 0 条，实际有数据。
- 一个级别失败时，另一个级别的文件仍可下载。
- 停止或重启服务后，之前的下载链接会失效，需要重新下载。

## 常见问题

| 现象 | 处理方法 |
|---|---|
| `command not found: uvicorn` | 没有激活虚拟环境，先执行 `source .venv/bin/activate` |
| `No module named 'app'` | 不在项目根目录，先 `cd` 到 `README.md` 所在的目录 |
| `address already in use` | 8000 端口被占用，可能是之前的服务还没关。关掉它，或换一个端口：`uvicorn app.main:app --port 8001`，然后打开 <http://127.0.0.1:8001> |
| 页面提示 `Failed to load target page` | 检查网址里的性状名是否正确，以及能否在浏览器里打开该网址 |

## 开发

修改代码后自动重启服务（重启会中断正在进行的下载）：

```bash
uvicorn app.main:app --reload
```

运行测试（使用模拟站点，不访问真实网站）：

```bash
python -m unittest
```
