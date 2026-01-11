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
import uuid

app = FastAPI()
app.mount("/static", StaticFiles(directory="static", html=True), name="static")

BASE_URL = "https://www.mbkbase.org"
TARGET_PAGE = "https://www.mbkbase.org/rice/phenotype/byTraitName/Germ/LBL"
PAGE_SIZE = 10000

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mbkbase-downloader")
VERIFY_SSL = os.getenv("MBKBASE_VERIFY_SSL", "false").lower() == "true"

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


async def run_job(job_id: str, target: str):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Referer": target,
        }

        transport = httpx.AsyncHTTPTransport(retries=2)
        async with httpx.AsyncClient(timeout=30, headers=headers, transport=transport, verify=VERIFY_SSL) as client:
            # First fetch to get pkey/subkey
            try:
                logger.info("Fetching target page: %s", target)
                r = await client.get(target)
                r.raise_for_status()
            except Exception as exc:
                logger.exception("Failed to load target page")
                async with jobs_lock:
                    jobs[job_id]["status"] = "error"
                    jobs[job_id]["detail"] = f"Failed to load target page: {exc}"
                return

            pkey, subkey = extract_pkey_subkey(r.text)
            if not pkey or not subkey:
                logger.error("Missing pkey/subkey in target page")
                async with jobs_lock:
                    jobs[job_id]["status"] = "error"
                    jobs[job_id]["detail"] = "Missing pkey or subkey in target page"
                return

            # Build data endpoint
            species = "rice"
            data_url = f"{BASE_URL}/phenotype/{species}/getValue/Germ/{pkey}/{subkey}/json"
            logger.info("Data API: %s", data_url)

            # Fetch first page to get total
            try:
                first = await fetch_json_page(client, data_url, {"draw": 1, "start": 0, "length": PAGE_SIZE})
            except Exception as exc:
                logger.exception("Failed to load data API page 1")
                async with jobs_lock:
                    jobs[job_id]["status"] = "error"
                    jobs[job_id]["detail"] = f"Failed to load data API: {exc}"
                return

            total = first.get("recordsTotal") or first.get("recordsFiltered") or 0
            if not isinstance(total, int):
                try:
                    total = int(total)
                except Exception:
                    total = 0
            total_pages = max(1, math.ceil(total / PAGE_SIZE))

            rows = []
            if first.get("data"):
                rows.extend(first["data"])

            async with jobs_lock:
                jobs[job_id]["total_pages"] = total_pages
                jobs[job_id]["current_page"] = 1

            logger.info("Total records: %s, pages: %s", total, total_pages)

            # Fetch remaining pages sequentially to avoid rate limits
            for page in range(2, total_pages + 1):
                start = (page - 1) * PAGE_SIZE
                try:
                    logger.info("Fetching page %s/%s (start=%s)", page, total_pages, start)
                    data = await fetch_json_page(client, data_url, {"draw": page, "start": start, "length": PAGE_SIZE})
                except Exception as exc:
                    logger.exception("Failed on page %s", page)
                    async with jobs_lock:
                        jobs[job_id]["status"] = "error"
                        jobs[job_id]["detail"] = f"Failed on page {page}: {exc}"
                    return
                rows.extend(data.get("data", []))
                async with jobs_lock:
                    jobs[job_id]["current_page"] = page
                await asyncio.sleep(0.2)

        # Build Excel
        wb = Workbook()
        ws = wb.active
        headers_row = ["Source", "Source Acc", "Germplasm", "Status", "Variety Group", "Origin", "Trait value"]
        ws.append(headers_row)
        for row in rows:
            cleaned = []
            for value in row:
                if isinstance(value, list):
                    cleaned.append(", ".join(str(v) for v in value))
                else:
                    cleaned.append(value)
            ws.append(cleaned)

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
        wb.save(tmp.name)
        tmp.close()

        async with jobs_lock:
            jobs[job_id]["status"] = "done"
            jobs[job_id]["file_path"] = tmp.name
    except Exception as exc:
        logger.exception("Unhandled job error")
        async with jobs_lock:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["detail"] = f"Unhandled error: {exc}"


@app.post("/api/start")
async def start_download(req: DownloadRequest):
    target = req.url or TARGET_PAGE
    job_id = uuid.uuid4().hex
    async with jobs_lock:
        jobs[job_id] = {
            "status": "running",
            "current_page": 0,
            "total_pages": 0,
            "detail": "",
            "file_path": "",
        }
    asyncio.create_task(run_job(job_id, target))
    return JSONResponse({"job_id": job_id})


@app.get("/api/status/{job_id}")
async def job_status(job_id: str):
    async with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job


@app.get("/api/result/{job_id}")
async def download_result(job_id: str):
    async with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if job["status"] == "error":
            raise HTTPException(status_code=400, detail=job.get("detail") or "Job failed")
        if job["status"] != "done":
            raise HTTPException(status_code=409, detail="Job not finished")
        path = job.get("file_path")
    return FileResponse(path, filename="mbkbase_phenotype.xlsx")


@app.get("/")
def index():
    return FileResponse("static/index.html")
