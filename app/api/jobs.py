from __future__ import annotations

import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/v1/system", tags=["system"])
_lock = threading.Lock()
_jobs: dict[str, dict] = {}
_processes: dict[str, subprocess.Popen] = {}
_ROOT = Path.cwd()
_DATASET = "data/processed/binance_spot_BTCUSDT_5m.parquet"
_HORIZONS = {"5m", "15m", "1h", "4h", "24h"}


class JobRequest(BaseModel):
    task: str
    horizon: str = "1h"
    exchange: str = "binance"
    market_type: str = "spot"


def _command(request: JobRequest) -> list[str]:
    if request.horizon not in _HORIZONS:
        raise HTTPException(422, "Unsupported horizon")
    if request.exchange not in {"binance", "bingx", "bitunix", "bybit", "okx", "lbank"}:
        raise HTTPException(422, "Unsupported exchange")
    if request.market_type not in {"spot", "swap"}:
        raise HTTPException(422, "Unsupported market type")
    base = [sys.executable, "-m"]
    if request.task == "build_dataset":
        return base + ["app.datasets.build", "--exchange", request.exchange, "--market-type", request.market_type]
    if request.task == "train":
        return base + ["app.models.train_baseline", "--dataset", _DATASET, "--horizon", request.horizon]
    if request.task == "walk_forward":
        return base + ["app.models.evaluate_walk_forward", "--dataset", _DATASET, "--horizon", request.horizon]
    if request.task == "label_balance":
        return base + ["app.models.analyze_label_balance", "--dataset", _DATASET, "--horizon", request.horizon]
    if request.task == "backfill":
        return base + ["app.ingestion.backfill", "--exchange", request.exchange, "--market-type", request.market_type, "--timeframe", "5m", "--lookback-days", "180"]
    raise HTTPException(422, "Unknown task")


def _refresh(job_id: str) -> dict:
    job = _jobs[job_id]
    process = _processes.get(job_id)
    if process and process.poll() is not None and job["status"] in {"running", "stopping"}:
        job["status"] = (
            "stopped" if job["status"] == "stopping"
            else ("completed" if process.returncode == 0 else "failed")
        )
        job["exit_code"] = process.returncode
        job["finished_at"] = datetime.now(timezone.utc).isoformat()
    log_path = Path(job["log_path"])
    if log_path.exists():
        job["output"] = log_path.read_text(encoding="utf-8", errors="replace")[-12000:]
    return {key: value for key, value in job.items() if key != "log_path"}


@router.get("/jobs")
def list_jobs():
    with _lock:
        return [_refresh(job_id) for job_id in reversed(list(_jobs))]


@router.post("/jobs")
def start_job(request: JobRequest):
    command = _command(request)
    job_id = uuid.uuid4().hex[:12]
    log_dir = _ROOT / "models" / "job_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{job_id}.log"
    try:
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                command, cwd=_ROOT, stdout=log, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, shell=False,
            )
    except OSError as exc:
        raise HTTPException(500, f"Could not start task: {exc}") from exc
    with _lock:
        if any(_refresh(existing_id)["status"] in {"running", "stopping"} for existing_id in _jobs):
            process.terminate()
            raise HTTPException(409, "Another pipeline job is already running")
        _jobs[job_id] = {
            "id": job_id, "task": request.task, "status": "running",
            "command": subprocess.list2cmdline(command),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "exit_code": None, "log_path": str(log_path), "output": "",
        }
        _processes[job_id] = process
        return _refresh(job_id)


@router.delete("/jobs/{job_id}")
def stop_job(job_id: str):
    with _lock:
        if job_id not in _jobs:
            raise HTTPException(404, "Job not found")
        process = _processes.get(job_id)
        if process and process.poll() is None:
            process.terminate()
            _jobs[job_id]["status"] = "stopping"
        return _refresh(job_id)

@router.get("/inventory")
def inventory():
    def files_in(folder: str, suffixes: tuple[str, ...]) -> list[dict]:
        directory = _ROOT / folder
        if not directory.exists():
            return []
        entries = []
        for path in directory.iterdir():
            if path.is_file() and path.suffix in suffixes:
                stat = path.stat()
                entries.append({
                    "name": path.name,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                    "type": path.suffix.lstrip("."),
                })
        return sorted(entries, key=lambda item: item["modified_at"], reverse=True)

    return {
        "datasets": files_in("data/processed", (".parquet", ".json")),
        "models": files_in("models/artifacts", (".txt", ".json", ".pkl", ".joblib")),
        "evaluations": files_in("models/evaluations", (".json",)),
        "logs": files_in("models/job_logs", (".log",)),
    }
