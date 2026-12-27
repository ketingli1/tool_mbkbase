from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import httpx
import asyncio
from bs4 import BeautifulSoup
import math
import tempfile
from typing import Optional
from openpyxl import Workbook
import logging
import os
import re
import uuid

app = FastAPI()
app.mount("/static", StaticFiles(directory="static", html=True), name="static")

BASE_URL = "https://www.mbkbase.org"
TARGET_PAGE = "https://www.mbkbase.org/rice/phenotype/byTraitName/Germ/LBL"
PAGE_SIZE = 10000

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mbkbase-downloader")
VERIFY_SSL = os.getenv("MBKBASE_VERIFY_SSL", "false").lower() == "true"

# The two tables on a trait page. They share one data API and differ only in the
# "api" path segment and in their columns.
LEVELS = {
    "germplasm": {
        "label": "Germplasm Level",
        "api": "Germ",
        "file_suffix": "Germplasm",
        "columns": ["Source", "Source Acc", "Germplasm", "Status", "Variety Group", "Origin", "Trait value"],
    },
    "sample": {
        "label": "Sample Level",
        "api": "Sample",
        "file_suffix": "Sample",
        "columns": ["Project", "Sample ID", "Germplasm", "Plant Year", "Plantation", "Design", "Trait value"],
    },
}

jobs = {}
jobs_lock = asyncio.Lock()


class DownloadRequest(BaseModel):
    url: Optional[str] = None


def extract_pkey_subkey(html: str):
    soup = BeautifulSoup(html, "html.parser")
    pkey = soup.select_one("#pkey")
    sub = soup.select_one("#germ_sub")
    if not pkey or not sub:
        return None, None
    return pkey.get("name"), sub.get("name")


async def fetch_json_page(client: httpx.AsyncClient, url: str, params: dict):
    resp = await client.get(url, params=params)
    resp.raise_for_status()
    return resp.json()


def describe_error(exc: Exception) -> str:
    # Some httpx errors, such as timeouts, have an empty message.
    return str(exc) or type(exc).__name__


def result_filename(pkey: str, level: str) -> str:
    trait = re.sub(r'[\\/:*?"<>|\s\x00-\x1f]+', "_", pkey)
    return f"{trait}_{LEVELS[level]['file_suffix']}.xlsx"


async def update_level(job_id: str, level: str, **fields):
    async with jobs_lock:
        jobs[job_id]["levels"][level].update(fields)


async def fail_job(job_id: str, detail: str):
    async with jobs_lock:
        jobs[job_id].update(status="error", detail=detail)


async def fetch_level_rows(client: httpx.AsyncClient, job_id: str, level: str, pkey: str, subkey: str) -> list:
    data_url = f"{BASE_URL}/phenotype/rice/getValue/{LEVELS[level]['api']}/{pkey}/{subkey}/json"
    logger.info("Data API: %s", data_url)

    rows = []
    total = 0
    total_pages = 1
    page = 1
    # Fetch pages sequentially to avoid rate limits
    while page <= total_pages:
        start = (page - 1) * PAGE_SIZE
        try:
            data = await fetch_json_page(client, data_url, {"draw": page, "start": start, "length": PAGE_SIZE})
            if page == 1:
                # The API count decides whether a level has data: the counts shown
                # on the trait page can be 0 for levels that do have records.
                total = int(data["recordsTotal"])
                total_pages = max(1, math.ceil(total / PAGE_SIZE))
            rows.extend(data["data"])
        except Exception as exc:
            raise RuntimeError(f"Failed on page {page}: {describe_error(exc)}") from exc
        logger.info("%s: fetched page %s/%s", level, page, total_pages)
        await update_level(job_id, level, current_page=page, total_pages=total_pages)
        page += 1
        await asyncio.sleep(0.2)

    if len(rows) < total:
        raise RuntimeError(f"Incomplete data: got {len(rows)} of {total} records")
    return rows


def build_workbook(level: str, rows: list) -> str:
    wb = Workbook()
    ws = wb.active
    ws.append(LEVELS[level]["columns"])
    for row in rows:
        ws.append([", ".join(str(v) for v in value) if isinstance(value, list) else value for value in row])

    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        wb.save(tmp)
    return tmp.name


async def run_level(client: httpx.AsyncClient, job_id: str, level: str, pkey: str, subkey: str):
    """Download one level. Failures stay on this level so the other can still finish."""
    try:
        await update_level(job_id, level, status="running")
        rows = await fetch_level_rows(client, job_id, level, pkey, subkey)
        if not rows:
            await update_level(job_id, level, status="empty")
            return
        # Large tables take seconds to write; keep serving status requests meanwhile.
        path = await asyncio.to_thread(build_workbook, level, rows)
        await update_level(
            job_id,
            level,
            status="done",
            rows=len(rows),
            filename=result_filename(pkey, level),
            file_path=path,
        )
    except Exception as exc:
        logger.exception("Failed to download %s", level)
        await update_level(job_id, level, status="error", detail=describe_error(exc))


async def run_job(job_id: str, target: str):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Referer": target,
        }

        transport = httpx.AsyncHTTPTransport(retries=2)
        async with httpx.AsyncClient(timeout=30, headers=headers, transport=transport, verify=VERIFY_SSL) as client:
            # First fetch to get pkey/subkey, which are valid for both levels
            try:
                logger.info("Fetching target page: %s", target)
                r = await client.get(target)
                r.raise_for_status()
            except Exception as exc:
                logger.exception("Failed to load target page")
                await fail_job(job_id, f"Failed to load target page: {describe_error(exc)}")
                return

            pkey, subkey = extract_pkey_subkey(r.text)
            if not pkey or not subkey:
                logger.error("Missing pkey/subkey in target page")
                await fail_job(job_id, "Missing pkey or subkey in target page")
                return

            for level in LEVELS:
                await run_level(client, job_id, level, pkey, subkey)

        async with jobs_lock:
            jobs[job_id]["status"] = "done"
    except Exception as exc:
        logger.exception("Unhandled job error")
        await fail_job(job_id, f"Unhandled error: {describe_error(exc)}")


@app.post("/api/start")
async def start_download(req: DownloadRequest):
    target = req.url or TARGET_PAGE
    job_id = uuid.uuid4().hex
    async with jobs_lock:
        jobs[job_id] = {
            "status": "running",
            "detail": "",
            "levels": {
                level: {
                    "status": "pending",
                    "current_page": 0,
                    "total_pages": 0,
                    "rows": 0,
                    "detail": "",
                    "filename": "",
                    "file_path": "",
                }
                for level in LEVELS
            },
        }
    asyncio.create_task(run_job(job_id, target))
    return JSONResponse({"job_id": job_id})


@app.get("/api/status/{job_id}")
async def job_status(job_id: str):
    async with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return {
            "status": job["status"],
            "detail": job["detail"],
            "levels": [
                {
                    "key": key,
                    "label": LEVELS[key]["label"],
                    **{name: value for name, value in level.items() if name != "file_path"},
                }
                for key, level in job["levels"].items()
            ],
        }


@app.get("/api/result/{job_id}/{level}")
async def download_result(job_id: str, level: str):
    async with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        result = job["levels"].get(level)
        if not result:
            raise HTTPException(status_code=404, detail="Level not found")
        if result["status"] == "error":
            raise HTTPException(status_code=400, detail=result["detail"])
        if result["status"] == "empty":
            raise HTTPException(status_code=404, detail="No data for this level")
        if result["status"] != "done":
            raise HTTPException(status_code=409, detail="Level not finished")
        path, filename = result["file_path"], result["filename"]
    return FileResponse(path, filename=filename)


@app.get("/")
def index():
    return FileResponse("static/index.html")
