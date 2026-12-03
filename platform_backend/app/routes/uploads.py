from fastapi import APIRouter, UploadFile, File, HTTPException
import csv
import io
import json

router = APIRouter(tags=["uploads"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_SUFFIXES = {".json", ".jsonl", ".csv"}


@router.post("/uploads/preview")
async def preview_telemetry_file(file: UploadFile = File(...)):
    # Preview-only starter endpoint. It does not persist or ingest uploaded records yet.
    filename = (file.filename or "").lower()
    suffix = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Supported formats: CSV, JSON, JSONL")

    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 5 MB limit")

    try:
        text = content.decode("utf-8")
        if suffix == ".json":
            parsed = json.loads(text)
            count = len(parsed) if isinstance(parsed, list) else 1
        elif suffix == ".jsonl":
            count = sum(1 for line in text.splitlines() if line.strip())
        else:
            count = max(0, sum(1 for _ in csv.reader(io.StringIO(text))) - 1)
    except (UnicodeDecodeError, json.JSONDecodeError, csv.Error):
        raise HTTPException(status_code=400, detail="Could not parse file; check its encoding and format")

    return {
        "filename": file.filename,
        "format": suffix[1:],
        "records_detected": count,
        "status": "preview_only",
        "next_step": "Validate each row against the common telemetry schema before ingestion."
    }
