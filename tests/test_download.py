import asyncio
import io
import logging
import tempfile
import unittest
from unittest import mock

import httpx
from openpyxl import load_workbook

from app import main

TRAIT_URL = "https://www.mbkbase.org/rice/phenotype/byTraitName/Germ/PH"
GERM_HEADER = ("Source", "Source Acc", "Germplasm", "Status", "Variety Group", "Origin", "Trait value")
SAMPLE_HEADER = ("Project", "Sample ID", "Germplasm", "Plant Year", "Plantation", "Design", "Trait value")


def germ_rows(count):
    return [["IRRI", f"IRGC {i}", f"G{i}", "Improved", "Indica", "China", i] for i in range(count)]


def sample_rows(count):
    return [["MBK1287", f"Sample_{i}", f"G{i}", 2015, "China", "-", i] for i in range(count)]


class FakeSite:
    """Stands in for mbkbase.org: one trait page plus the paged data API."""

    def __init__(self, germ=(), sample=(), pkey="PH", page_counts=(0, 0)):
        self.rows = {"Germ": list(germ), "Sample": list(sample)}
        self.pkey = pkey
        self.page_counts = page_counts
        self.page_status = 200
        self.failing = {}  # level -> start offset whose request returns HTTP 500
        self.override = {}  # level -> raw JSON payload

    def __call__(self, request):
        parts = request.url.path.strip("/").split("/")
        if parts[0] == "rice":
            return httpx.Response(self.page_status, text=(
                f'<span id="pkey" name="{self.pkey}"></span><div id="germ_sub" name="sub"></div>'
                f"<table><tr><td>Level-I Records:</td><td>{self.page_counts[0]}</td>"
                f"<td>Level-II Records:</td><td>{self.page_counts[1]}</td></tr></table>"
            ))
        level = parts[3]
        start = int(request.url.params["start"])
        length = int(request.url.params["length"])
        if self.failing.get(level) == start:
            return httpx.Response(500)
        if level in self.override:
            return httpx.Response(200, json=self.override[level])
        rows = self.rows[level]
        # The real API returns the totals as strings.
        return httpx.Response(200, json={
            "recordsTotal": str(len(rows)),
            "recordsFiltered": str(len(rows)),
            "data": rows[start:start + length],
        })


class DownloadTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patcher in (
            mock.patch.object(tempfile, "tempdir", tmp.name),
            mock.patch.object(main, "PAGE_SIZE", 2),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    async def asyncSetUp(self):
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://test")
        self.addAsyncCleanup(self.api.aclose)

    async def run_download(self, site):
        """Start a job against the fake site and return (job_id, final status)."""
        with mock.patch.object(main.httpx, "AsyncHTTPTransport", lambda **_: httpx.MockTransport(site)):
            job_id = (await self.api.post("/api/start", json={"url": TRAIT_URL})).json()["job_id"]
            async with asyncio.timeout(10):
                while True:
                    info = (await self.api.get(f"/api/status/{job_id}")).json()
                    if info["status"] != "running":
                        return job_id, info
                    await asyncio.sleep(0.01)

    async def fetch_sheet(self, job_id, level):
        resp = await self.api.get(f"/api/result/{job_id}/{level}")
        self.assertEqual(resp.status_code, 200, resp.text[:200])
        sheet = load_workbook(io.BytesIO(resp.content)).active
        return resp, list(sheet.iter_rows(values_only=True))

    async def test_both_levels_produce_their_own_file_with_all_pages(self):
        job_id, info = await self.run_download(FakeSite(germ_rows(5), sample_rows(3)))

        self.assertEqual(info["status"], "done")
        self.assertEqual([lv["key"] for lv in info["levels"]], ["germplasm", "sample"])
        self.assertEqual([lv["status"] for lv in info["levels"]], ["done", "done"])
        self.assertEqual([lv["rows"] for lv in info["levels"]], [5, 3])
        self.assertEqual([lv["total_pages"] for lv in info["levels"]], [3, 2])

        _, germ = await self.fetch_sheet(job_id, "germplasm")
        self.assertEqual(germ, [GERM_HEADER] + [tuple(r) for r in germ_rows(5)])
        _, sample = await self.fetch_sheet(job_id, "sample")
        self.assertEqual(sample, [SAMPLE_HEADER] + [tuple(r) for r in sample_rows(3)])

    async def test_files_are_named_after_trait_and_level(self):
        job_id, info = await self.run_download(FakeSite(germ_rows(1), sample_rows(1)))

        self.assertEqual([lv["filename"] for lv in info["levels"]], ["PH_Germplasm.xlsx", "PH_Sample.xlsx"])
        for level, name in (("germplasm", "PH_Germplasm.xlsx"), ("sample", "PH_Sample.xlsx")):
            resp, _ = await self.fetch_sheet(job_id, level)
            self.assertIn(f'filename="{name}"', resp.headers["content-disposition"])

    async def test_characters_not_allowed_in_filenames_are_replaced(self):
        _, info = await self.run_download(FakeSite(germ_rows(1), pkey="A/B:C"))

        self.assertEqual(info["levels"][0]["filename"], "A_B_C_Germplasm.xlsx")

    async def test_level_without_data_is_empty_and_has_no_file(self):
        for germ, sample, expected in (
            (germ_rows(1), [], ["done", "empty"]),
            ([], sample_rows(1), ["empty", "done"]),
            ([], [], ["empty", "empty"]),
        ):
            with self.subTest(expected=expected):
                job_id, info = await self.run_download(FakeSite(germ, sample))
                self.assertEqual(info["status"], "done")
                self.assertEqual([lv["status"] for lv in info["levels"]], expected)
                for level in info["levels"]:
                    resp = await self.api.get(f"/api/result/{job_id}/{level['key']}")
                    self.assertEqual(resp.status_code, 200 if level["status"] == "done" else 404)

    async def test_api_count_wins_over_page_count(self):
        site = FakeSite(sample=sample_rows(3), page_counts=(9, 0))
        _, info = await self.run_download(site)

        self.assertEqual([lv["status"] for lv in info["levels"]], ["empty", "done"])
        self.assertEqual(info["levels"][1]["rows"], 3)

    async def test_failed_level_does_not_affect_the_other(self):
        for failing, ok, index in (("Germ", "sample", 0), ("Sample", "germplasm", 1)):
            with self.subTest(failing=failing):
                site = FakeSite(germ_rows(3), sample_rows(3))
                site.failing = {failing: 2}
                job_id, info = await self.run_download(site)

                failed = info["levels"][index]
                self.assertEqual(info["status"], "done")
                self.assertEqual(failed["status"], "error")
                self.assertIn("page 2", failed["detail"])
                self.assertEqual((await self.api.get(f"/api/result/{job_id}/{failed['key']}")).status_code, 400)
                _, rows = await self.fetch_sheet(job_id, ok)
                self.assertEqual(len(rows), 4)

    async def test_unusable_api_reply_is_an_error_not_empty(self):
        for payload in ({"data": []}, {"recordsTotal": "abc", "data": []}, {"recordsTotal": "5", "data": []}):
            with self.subTest(payload=payload):
                site = FakeSite(sample=sample_rows(1))
                site.override = {"Germ": payload}
                _, info = await self.run_download(site)

                self.assertEqual([lv["status"] for lv in info["levels"]], ["error", "done"])
                self.assertTrue(info["levels"][0]["detail"])

    async def test_multiple_values_are_joined_in_one_cell(self):
        row = ["Japan176", "Sample_Line105", "AICHIASAHI_1", [2013, 2014], "-", "-", [96, 87.6]]
        job_id, _ = await self.run_download(FakeSite(sample=[row]))

        _, rows = await self.fetch_sheet(job_id, "sample")
        self.assertEqual(rows[1][3], "2013, 2014")
        self.assertEqual(rows[1][6], "96, 87.6")

    async def test_unreachable_trait_page_fails_the_job(self):
        site = FakeSite()
        site.page_status = 500
        _, info = await self.run_download(site)

        self.assertEqual(info["status"], "error")
        self.assertIn("Failed to load target page", info["detail"])

    async def test_unknown_job_and_level_return_404(self):
        job_id, _ = await self.run_download(FakeSite(germ_rows(1)))

        self.assertEqual((await self.api.get("/api/status/nope")).status_code, 404)
        self.assertEqual((await self.api.get("/api/result/nope/sample")).status_code, 404)
        self.assertEqual((await self.api.get(f"/api/result/{job_id}/nope")).status_code, 404)


if __name__ == "__main__":
    unittest.main()
