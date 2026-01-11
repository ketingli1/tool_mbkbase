# MBKBase Phenotype Downloader (FastAPI)

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open http://127.0.0.1:8000 in your browser.

## Notes
- Default target is LBL germplasm phenotype page.
- The backend uses MBKBase DataTables API and exports xlsx.
