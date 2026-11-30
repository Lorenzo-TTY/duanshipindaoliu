# -*- coding: utf-8 -*-
"""批量分析任务队列（纯标准库、HTTP 无关）。

职责（work/product_design/product_architecture_v1.1_addendum.md §1）：
- 后台线程执行「项目级批量分析」：逐条视频 ``decompose → features → score → advice``；
- 逐项状态机：``pending → decomposing → scoring → done``；失败 ``failed`` 可重试；
- 任务状态机：``pending（排队）→ running → done | partial | failed | cancelled``；
- 进度查询（任务级 progress / 当前项 / 逐项状态）、取消、重试；
- 任务快照持久化到 ``userdata/jobs/<job_id>.json``（服务重启后旧任务标记中断）。

设计约束：
- 不依赖任何第三方库；不 import projects/server（避免循环依赖）；
- HTTP 层由 ``projects.py`` 提供，本模块只暴露 ``JobQueue`` / ``Job`` / ``JobError``；
- 一个任务一个后台 daemon 线程，任务内逐项串行；全局并发任务数可配（默认 2）；
- 所有公开方法线程安全。

契约见 ``work/product_workspace/api_contract.md``。
"""
from __future__ import annotations

import copy
import json
import os
import re
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

__all__ = [
    "CST",
    "ITEM_STATUSES",
    "JOB_STATUSES",
    "Job",
    "JobError",
    "JobItemError",
    "JobQueue",
    "now_iso",
]

CST = timezone(timedelta(hours=8))

ITEM_STATUSES = ("pending", "decomposing", "scoring", "done", "failed", "skipped", "cancelled")
JOB_STATUSES = ("pending", "running", "done", "partial", "failed", "cancelled")

JOB_ID_RE = re.compile(r"^job_[A-Za-z0-9_]{4,64}$")

# 单项进度（阶段 → 0..1）
_STAGE_PROGRESS = {
    "pending": 0.0,
    "decomposing": 0.35,
    "scoring": 0.7,
    "done": 1.0,
    "failed": 1.0,
    "skipped": 1.0,
    "cancelled": 1.0,
}

_MAX_LOGS = 200
_PERSIST_INTERVAL_S = 0.25


def now_iso() -> str:
    """东八区 ISO 时间（与产品其他模块一致）。"""
    return datetime.now(CST).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# 异常
# ---------------------------------------------------------------------------
class JobError(Exception):
    """任务级错误（可转 HTTP 错误响应）。"""

    def __init__(self, code: str, message: str, next_steps: Optional[List[str]] = None,
                 http_status: int = 400, details: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.next_steps = list(next_steps or [])
        self.http_status = int(http_status or 400)
        self.details = details or {}
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": False, "code": self.code, "message": self.message,
                "next_steps": self.next_steps, "details": self.details}


class JobItemError(JobError):
    """单项失败（runner 抛出后该视频标记 failed，不中断整个任务）。"""


class JobCancelled(Exception):
    """runner 内部检测到取消时抛出。"""


# ---------------------------------------------------------------------------
# Job
# ---------------------------------------------------------------------------
def _new_item(raw: Dict[str, Any], order: int) -> Dict[str, Any]:
    key = str(raw.get("key") or raw.get("path") or "")
    path = str(raw.get("path") or key)
    name = str(raw.get("name") or Path(path).name or key)
    return {
        "key": key,
        "path": path,
        "name": name,
        "kind": str(raw.get("kind") or "video"),
        "status": "pending",
        "stage": None,
        "progress": 0.0,
        "attempts": 0,
        "order": order,
        "error": None,
        "analysis": None,
        "started_at": None,
        "finished_at": None,
        "updated_at": now_iso(),
    }


class Job:
    """一个批量分析任务（线程安全）。"""

    def __init__(self, kind: str, items: List[Dict[str, Any]],
                 project_id: Optional[str] = None, project_name: Optional[str] = None,
                 meta: Optional[Dict[str, Any]] = None, job_id: Optional[str] = None):
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self.id = job_id or self._make_id()
        self.kind = str(kind or "project_analyze")
        self.project_id = project_id
        self.project_name = project_name
        self.meta = dict(meta or {})
        self.items: List[Dict[str, Any]] = [_new_item(item, i) for i, item in enumerate(items or [])]
        self._index: Dict[str, Dict[str, Any]] = {item["key"]: item for item in self.items}
        self.status = "pending"
        self.message = ""
        self.next_steps: List[str] = []
        self.logs: List[Dict[str, str]] = []
        self.queued_at = now_iso()
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.cancel_requested = False
        self.runner: Optional[Callable[["Dict[str, Any]", "Job"], Dict[str, Any]]] = None
        self.on_finish: Optional[Callable[["Job"], None]] = None
        self._persist_fn: Optional[Callable[["Job"], None]] = None
        self._last_persist = 0.0

    # ---- 基础 ----
    @staticmethod
    def _make_id() -> str:
        stamp = datetime.now(CST).strftime("%Y%m%d_%H%M%S")
        return "job_%s_%s" % (stamp, uuid.uuid4().hex[:6])

    def log(self, message: str, level: str = "info") -> None:
        with self._lock:
            self.logs.append({"t": now_iso(), "level": str(level), "message": str(message)[:500]})
            if len(self.logs) > _MAX_LOGS:
                del self.logs[: len(self.logs) - _MAX_LOGS]

    def persist(self) -> None:
        fn = self._persist_fn
        if fn is not None:
            try:
                fn(self)
            except Exception:  # 持久化失败不应影响任务执行
                pass

    def _persist_throttled(self) -> None:
        now = time.time()
        if now - self._last_persist >= _PERSIST_INTERVAL_S:
            self._last_persist = now
            self.persist()

    # ---- 状态 ----
    def set_status(self, status: str) -> None:
        if status not in JOB_STATUSES:
            return
        with self._lock:
            self.status = status
            if status == "running" and not self.started_at:
                self.started_at = now_iso()
            if status in ("done", "partial", "failed", "cancelled"):
                self.finished_at = now_iso()
        self.persist()

    def set_message(self, message: str, next_steps: Optional[List[str]] = None) -> None:
        with self._lock:
            self.message = str(message or "")
            if next_steps is not None:
                self.next_steps = list(next_steps or [])

    def get_item(self, key: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._index.get(str(key))

    def item(self, key: str) -> Optional[Dict[str, Any]]:
        """返回 item 的副本（供 runner 只读使用）。"""
        with self._lock:
            item = self._index.get(str(key))
            return copy.deepcopy(item) if item else None

    def update_item(self, key: str, status: Optional[str] = None, stage: Optional[str] = None,
                    progress: Optional[float] = None, error: Optional[Dict[str, Any]] = None,
                    analysis: Optional[Dict[str, Any]] = None) -> None:
        """runner 更新单项状态/阶段/进度。"""
        with self._lock:
            item = self._index.get(str(key))
            if item is None:
                return
            if status is not None and status in ITEM_STATUSES:
                item["status"] = status
                if status in ("done", "failed", "skipped", "cancelled"):
                    item["finished_at"] = now_iso()
                    if status in ("done", "failed"):
                        item["progress"] = 1.0
                elif status in ("decomposing", "scoring"):
                    if not item["started_at"]:
                        item["started_at"] = now_iso()
            if stage is not None:
                item["stage"] = str(stage)
            if progress is not None:
                item["progress"] = round(max(0.0, min(1.0, float(progress))), 4)
            elif stage is not None and status not in ("done", "failed", "skipped", "cancelled"):
                item["progress"] = max(float(item.get("progress") or 0.0),
                                       _STAGE_PROGRESS.get(str(stage), 0.0))
            if error is not None:
                item["error"] = error
            if analysis is not None:
                item["analysis"] = analysis
            item["updated_at"] = now_iso()
        self._persist_throttled()

    def mark_item_failed(self, key: str, error: Dict[str, Any]) -> None:
        self.update_item(key, status="failed", error=error)

    def mark_item_done(self, key: str, analysis: Optional[Dict[str, Any]] = None) -> None:
        self.update_item(key, status="done", stage="done", progress=1.0, analysis=analysis)

    # ---- 取消 ----
    def request_cancel(self) -> None:
        with self._lock:
            self.cancel_requested = True
        self._cancel.set()
        self.log("收到取消请求")

    def is_cancelled(self) -> bool:
        return self._cancel.is_set()

    def raise_if_cancelled(self) -> None:
        if self._cancel.is_set():
            raise JobCancelled()

    # ---- 进度 ----
    def counts(self) -> Dict[str, int]:
        with self._lock:
            counts = {"total": len(self.items), "done": 0, "failed": 0,
                      "cancelled": 0, "skipped": 0, "pending": 0, "running": 0}
            for item in self.items:
                status = item.get("status") or "pending"
                if status in ("decomposing", "scoring"):
                    counts["running"] += 1
                elif status in counts:
                    counts[status] += 1
                else:
                    counts["pending"] += 1
            return counts

    def progress(self) -> float:
        with self._lock:
            if not self.items:
                return 1.0 if self.status == "done" else 0.0
            total = 0.0
            for item in self.items:
                if item.get("status") in ("done", "failed", "skipped", "cancelled"):
                    total += 1.0
                else:
                    total += float(item.get("progress") or 0.0)
            return round(max(0.0, min(1.0, total / len(self.items))), 4)

    def current(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            for item in self.items:
                if item.get("status") in ("decomposing", "scoring"):
                    return {"key": item["key"], "path": item["path"],
                            "name": item["name"], "stage": item.get("stage")}
            for item in self.items:
                if item.get("status") == "pending":
                    return {"key": item["key"], "path": item["path"],
                            "name": item["name"], "stage": "pending"}
        return None

    def can_retry(self) -> bool:
        with self._lock:
            return any(item.get("status") == "failed" for item in self.items)

    # ---- 快照 ----
    def snapshot(self, detail: bool = True, include_logs: bool = False) -> Dict[str, Any]:
        with self._lock:
            counts = self.counts()
            out: Dict[str, Any] = {
                "id": self.id,
                "kind": self.kind,
                "project_id": self.project_id,
                "project_name": self.project_name,
                "status": self.status,
                "total": counts["total"],
                "done": counts["done"],
                "failed": counts["failed"],
                "cancelled": counts["cancelled"],
                "skipped": counts["skipped"],
                "pending": counts["pending"],
                "running": counts["running"],
                "progress": self.progress(),
                "current": self.current(),
                "queued_at": self.queued_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "elapsed_ms": self._elapsed_ms(),
                "can_retry": counts["failed"] > 0,
                "cancel_requested": bool(self.cancel_requested),
                "message": self.message,
                "next_steps": list(self.next_steps),
                "meta": dict(self.meta),
            }
            if detail:
                out["items"] = [copy.deepcopy(item) for item in self.items]
            if include_logs:
                out["logs"] = list(self.logs[-30:])
            return out

    def _elapsed_ms(self) -> Optional[int]:
        try:
            if not self.started_at:
                return None
            begin = datetime.fromisoformat(self.started_at)
            end = (datetime.fromisoformat(self.finished_at)
                   if self.finished_at else datetime.now(CST))
            return int(max(0.0, (end - begin).total_seconds() * 1000))
        except (ValueError, TypeError):
            return None

    def to_store(self) -> Dict[str, Any]:
        """持久化结构（可 JSON 序列化）。"""
        snap = self.snapshot(detail=True, include_logs=True)
        snap["_store_version"] = 1
        return snap


# ---------------------------------------------------------------------------
# JobQueue
# ---------------------------------------------------------------------------
class JobQueue:
    """后台批量任务队列（线程安全单例由调用方持有）。"""

    def __init__(self, jobs_dir_provider: Callable[[], Path],
                 max_concurrent: int = 2,
                 ttl_s: int = 7 * 24 * 3600,
                 max_keep: int = 200):
        self._dir_provider = jobs_dir_provider
        self._max_concurrent = max(1, int(max_concurrent or 1))
        self._ttl_s = max(3600, int(ttl_s or 7 * 24 * 3600))
        self._max_keep = max(20, int(max_keep or 200))
        self._lock = threading.RLock()
        self._jobs: Dict[str, Job] = {}
        self._order: List[str] = []
        self._slots = threading.Semaphore(self._max_concurrent)

    # ---- 目录 / 持久化 ----
    def jobs_dir(self) -> Path:
        try:
            root = Path(self._dir_provider())
        except Exception:
            root = Path(os.environ.get("PRODUCT_USERDATA") or ".") / "jobs"
        return root

    def _persist(self, job: Job) -> None:
        directory = self.jobs_dir()
        try:
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / (job.id + ".json")
            tmp = directory / (job.id + ".json.tmp")
            payload = json.dumps(job.to_store(), ensure_ascii=False)
            tmp.write_text(payload, encoding="utf-8")
            os.replace(str(tmp), str(target))
            self._prune_store()
        except OSError:
            pass

    def _prune_store(self) -> None:
        directory = self.jobs_dir()
        if not directory.is_dir():
            return
        try:
            files = sorted(directory.glob("job_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return
        now = time.time()
        for index, path in enumerate(files):
            try:
                too_old = (now - path.stat().st_mtime) > self._ttl_s
            except OSError:
                continue
            if index >= self._max_keep or too_old:
                try:
                    path.unlink()
                except OSError:
                    pass

    def _load_from_store(self, job_id: str) -> Optional[Dict[str, Any]]:
        if not JOB_ID_RE.match(str(job_id or "")):
            return None
        path = self.jobs_dir() / (job_id + ".json")
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        # 进程重启后，未完成任务标记为失败（避免前端永远转圈）
        if data.get("status") in ("pending", "running"):
            data["status"] = "failed"
            data["message"] = data.get("message") or "服务已重启，任务被中断，请重试失败项"
            data["next_steps"] = data.get("next_steps") or ["在项目工作区点击「重试失败项」重新分析"]
            data["finished_at"] = data.get("finished_at") or now_iso()
            for item in data.get("items") or []:
                if isinstance(item, dict) and item.get("status") in ("pending", "decomposing", "scoring"):
                    item["status"] = "failed"
                    item["error"] = {"code": "INTERRUPTED", "message": "服务重启，任务中断",
                                     "next_steps": ["重试该视频"]}
            try:
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
        return data

    # ---- 提交 ----
    def submit(self, kind: str, items: List[Dict[str, Any]],
               runner: Callable[[Dict[str, Any], Job], Dict[str, Any]],
               project_id: Optional[str] = None, project_name: Optional[str] = None,
               meta: Optional[Dict[str, Any]] = None,
               on_finish: Optional[Callable[[Job], None]] = None) -> Job:
        if not callable(runner):
            raise JobError("BAD_RUNNER", "任务缺少可执行的 runner", http_status=500)
        job = Job(kind=kind, items=list(items or []), project_id=project_id,
                  project_name=project_name, meta=meta or {})
        job.runner = runner
        job.on_finish = on_finish
        job._persist_fn = self._persist
        job.persist()
        with self._lock:
            self._jobs[job.id] = job
            self._order.append(job.id)
            self._prune_memory()
        thread = threading.Thread(target=self._worker, args=(job,), name="lf-job-" + job.id[-6:],
                                  daemon=True)
        thread.start()
        return job

    def _prune_memory(self) -> None:
        finished = [jid for jid in self._order
                    if self._jobs.get(jid) and self._jobs[jid].status in
                    ("done", "partial", "failed", "cancelled")]
        overflow = len(self._order) - self._max_keep
        if overflow <= 0:
            return
        removable = finished[:overflow]
        for jid in removable:
            self._jobs.pop(jid, None)
            try:
                self._order.remove(jid)
            except ValueError:
                pass

    # ---- 执行 ----
    def _worker(self, job: Job) -> None:
        acquired = False
        try:
            # 等并发槽位（期间响应取消）
            while not job.is_cancelled():
                if self._slots.acquire(timeout=0.2):
                    acquired = True
                    break
            if job.is_cancelled():
                self._finish_cancelled(job)
                return
            job.set_status("running")
            job.log("开始批量分析（%d 项）" % len(job.items))
            for item in list(job.items):
                if job.is_cancelled():
                    self._mark_rest_cancelled(job)
                    break
                key = item["key"]
                current = job.get_item(key)
                if current is None or current.get("status") != "pending":
                    continue
                with job._lock:
                    current["attempts"] = int(current.get("attempts") or 0) + 1
                    current["started_at"] = now_iso()
                    current["updated_at"] = now_iso()
                try:
                    summary = job.runner(job.item(key), job) if job.runner else None
                    if job.is_cancelled():
                        job.update_item(key, status="cancelled")
                        self._mark_rest_cancelled(job)
                        break
                    job.mark_item_done(key, summary if isinstance(summary, dict) else None)
                except JobCancelled:
                    job.update_item(key, status="cancelled")
                    self._mark_rest_cancelled(job)
                    break
                except JobItemError as exc:
                    job.mark_item_failed(key, {"code": exc.code, "message": exc.message,
                                              "next_steps": list(exc.next_steps),
                                              "details": exc.details})
                    job.log("视频 %s 失败：%s" % (item.get("name"), exc.message), level="warn")
                except Exception as exc:  # 单项未知异常不中断整批
                    traceback.print_exc()
                    job.mark_item_failed(key, {"code": "ITEM_ERROR", "message": str(exc),
                                              "next_steps": ["重试该视频", "查看服务端日志"]})
                job.persist()
            if job.is_cancelled():
                if job.status not in ("cancelled",):
                    job.set_status("cancelled")
            else:
                counts = job.counts()
                if counts["total"] and counts["done"] == counts["total"]:
                    job.set_status("done")
                    job.set_message("全部完成")
                elif counts["done"] > 0:
                    job.set_status("partial")
                    job.set_message("部分完成：%d 成功 / %d 失败" % (counts["done"], counts["failed"]),
                                    next_steps=["在进度面板点击「重试失败项」重新分析失败视频"]
                                    if counts["failed"] else [])
                else:
                    job.set_status("failed")
                    job.set_message("全部失败：%d 项" % counts["failed"],
                                    next_steps=["检查 ffmpeg / 文案文件是否存在后重试"])
            job.log("任务结束：%s" % job.status)
        except Exception as exc:  # 兜底：worker 自身异常
            traceback.print_exc()
            job.set_status("failed")
            job.set_message("任务执行异常：%s" % exc,
                            next_steps=["查看服务端日志", "重新发起分析"])
        finally:
            if acquired:
                self._slots.release()
            job.persist()
            if job.on_finish is not None:
                try:
                    job.on_finish(job)
                except Exception:
                    traceback.print_exc()

    def _mark_rest_cancelled(self, job: Job) -> None:
        with job._lock:
            for item in job.items:
                if item.get("status") == "pending":
                    item["status"] = "cancelled"
                    item["finished_at"] = now_iso()
                    item["updated_at"] = now_iso()
                    item["progress"] = 1.0
        job.set_status("cancelled")
        job.set_message("任务已取消", next_steps=["可重新发起批量分析"])

    def _finish_cancelled(self, job: Job) -> None:
        self._mark_rest_cancelled(job)
        job.persist()

    # ---- 查询 ----
    def get(self, job_id: str, detail: bool = True) -> Optional[Dict[str, Any]]:
        job_id = str(job_id or "").strip()
        with self._lock:
            job = self._jobs.get(job_id)
        if job is not None:
            return job.snapshot(detail=detail, include_logs=True)
        return self._load_from_store(job_id)

    def list(self, project_id: Optional[str] = None, limit: int = 20,
             kind: Optional[str] = None) -> List[Dict[str, Any]]:
        limit = max(1, min(int(limit or 20), 100))
        found: Dict[str, Dict[str, Any]] = {}
        with self._lock:
            for jid in reversed(self._order):
                job = self._jobs.get(jid)
                if job is None:
                    continue
                snap = job.snapshot(detail=False)
                found[jid] = snap
        # 持久化历史（重启后仍可看到）
        try:
            directory = self.jobs_dir()
            if directory.is_dir():
                paths_found = sorted(directory.glob("job_*.json"), key=lambda p: p.stat().st_mtime,
                                     reverse=True)[: limit * 3]
                for path in paths_found:
                    jid = path.stem
                    if jid in found:
                        continue
                    data = self._load_from_store(jid)
                    if data:
                        found[jid] = {k: v for k, v in data.items()
                                      if k not in ("items", "logs")}
        except OSError:
            pass
        rows = list(found.values())
        if project_id:
            rows = [row for row in rows if row.get("project_id") == project_id]
        if kind:
            rows = [row for row in rows if row.get("kind") == kind]
        rows.sort(key=lambda row: str(row.get("queued_at") or ""), reverse=True)
        return rows[:limit]

    def active_for_project(self, project_id: str) -> List[Dict[str, Any]]:
        rows = self.list(project_id=project_id, limit=50)
        return [row for row in rows if row.get("status") in ("pending", "running")]

    # ---- 取消 / 重试 ----
    def cancel(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None:
            stored = self._load_from_store(job_id)
            if stored is None:
                raise JobError("JOB_NOT_FOUND", "任务不存在或已过期", http_status=404,
                               next_steps=["GET /api/jobs 查看当前任务"])
            raise JobError("JOB_NOT_RUNNING", "任务已结束，无法取消", http_status=409,
                           next_steps=["刷新任务列表"])
        job.request_cancel()
        if job.status in ("pending", "running"):
            # running 情况由 worker 在下一个检查点结束；pending 直接标记
            if job.status == "pending":
                self._finish_cancelled(job)
        return job.snapshot(detail=True)

    def retry(self, job_id: str, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(str(job_id))
        if job is None:
            raise JobError(
                "JOB_EXPIRED", "任务已过期或服务已重启，无法原地重试",
                next_steps=["在该项目上重新发起批量分析（可只选失败视频）"], http_status=409)
        if job.status in ("pending", "running"):
            raise JobError("JOB_RUNNING", "任务仍在进行，请等待完成后再重试",
                           http_status=409, next_steps=["等待任务结束后查看失败项"])
        wanted = set()
        if keys:
            wanted = {str(k) for k in keys if str(k)}
        failed = []
        for item in job.items:
            if item.get("status") != "failed":
                continue
            if wanted and item["key"] not in wanted:
                continue
            failed.append({"key": item["key"], "path": item["path"],
                           "name": item.get("name"), "kind": item.get("kind") or "video"})
        if not failed:
            raise JobError("NOTHING_TO_RETRY", "没有需要重试的失败项", http_status=409,
                           next_steps=["查看任务逐项状态"])
        new_job = self.submit(
            kind=job.kind,
            items=failed,
            runner=job.runner,
            project_id=job.project_id,
            project_name=job.project_name,
            meta=dict(job.meta, retried_from=job.id, retry_keys=[item["key"] for item in failed]),
            on_finish=job.on_finish,
        )
        return {"job_id": new_job.id, "retried": [item["key"] for item in failed],
                "job": new_job.snapshot(detail=False)}


# ---------------------------------------------------------------------------
# 便捷工具
# ---------------------------------------------------------------------------
def item_analysis_summary(analysis: Dict[str, Any]) -> Dict[str, Any]:
    """从 skill_bridge.analyze 结果提取 UI 用的轻量摘要（供 state/tree 状态徽标）。

    兼容新口径（``primary`` / ``dei_measured`` / ``dei_content`` / ``plain``）与早期
    （``v1``/``v2``）返回结构。
    """
    analysis = analysis if isinstance(analysis, dict) else {}
    primary = analysis.get("primary") if isinstance(analysis.get("primary"), dict) else {}
    v2 = analysis.get("v2") if isinstance(analysis.get("v2"), dict) else {}
    v1 = analysis.get("v1") if isinstance(analysis.get("v1"), dict) else {}
    advice = analysis.get("advice") if isinstance(analysis.get("advice"), dict) else {}
    score = primary.get("score")
    if score is None:
        for candidate in (analysis.get("dei_measured"), analysis.get("dei_content"),
                          v2.get("dei"), v1.get("score")):
            if candidate is not None:
                score = candidate
                break
    tier = primary.get("tier") or v2.get("tier") or analysis.get("dei_measured_tier") \
        or analysis.get("dei_content_tier")
    tier_label = (primary.get("label") or primary.get("tier_label") or v2.get("tier_label")
                  or analysis.get("dei_measured_tier_label")
                  or analysis.get("dei_content_tier_label"))
    items = advice.get("items") or []
    return {
        "engine": analysis.get("engine"),
        "caliber": analysis.get("caliber") or primary.get("caliber"),
        "primary": {"metric": primary.get("metric"), "score": score,
                    "label": tier_label, "tier": tier},
        "tier": tier,
        "tier_label": tier_label,
        "tier_plain": primary.get("tier_plain"),
        "score": score,
        "v1_score": v1.get("score"),
        "dei": analysis.get("dei_measured") if analysis.get("dei_measured") is not None
        else (analysis.get("dei_content") if analysis.get("dei_content") is not None
              else v2.get("dei")),
        "advice_count": len(items),
        "fallback_to_v1": bool(analysis.get("fallback_to_v1")),
        "elapsed_ms": analysis.get("elapsed_ms"),
        "generated_at": analysis.get("generated_at"),
    }


def summarize_error(exc: BaseException) -> Dict[str, Any]:
    """异常 → 统一 error 结构。"""
    if isinstance(exc, JobError):
        return {"code": exc.code, "message": exc.message,
                "next_steps": list(exc.next_steps), "details": exc.details}
    return {"code": "INTERNAL_ERROR", "message": str(exc) or exc.__class__.__name__,
            "next_steps": ["查看服务端日志", "重试"]}
