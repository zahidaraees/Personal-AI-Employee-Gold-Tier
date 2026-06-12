"""
core/memory.py — Persistent agent memory backed by the Vault filesystem.

Provides:
- Seen-ID persistence (survives restarts — fixes Gmail re-processing bug).
- Task queue persistence (survives API failures — graceful degradation).
- Key/value store for lightweight agent state.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Set

from config import VAULT_DIR
from utils.logger import logger

__all__ = ["Memory"]

_MEMORY_DIR = VAULT_DIR / ".memory"
_SEEN_IDS_FILE = _MEMORY_DIR / "seen_ids.json"
_TASK_QUEUE_FILE = _MEMORY_DIR / "task_queue.json"
_KV_STORE_FILE = _MEMORY_DIR / "kv_store.json"


class Memory:
    """
    Thread-safe, file-backed agent memory.

    All writes are atomic (write-to-tmp + rename) to prevent corruption.
    """

    _lock = threading.Lock()

    def __init__(self) -> None:
        _MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    # ── Seen IDs (watcher dedup across restarts) ──────────────────────────────

    def load_seen_ids(self, namespace: str) -> Set[str]:
        """Load the set of already-processed IDs for a watcher namespace."""
        data = self._read_json(_SEEN_IDS_FILE)
        return set(data.get(namespace, []))

    def save_seen_ids(self, namespace: str, ids: Set[str]) -> None:
        """Persist seen IDs for a watcher namespace."""
        with self._lock:
            data = self._read_json(_SEEN_IDS_FILE)
            data[namespace] = list(ids)
            self._write_json(_SEEN_IDS_FILE, data)

    def add_seen_id(self, namespace: str, id_: str) -> None:
        """Mark a single ID as seen."""
        ids = self.load_seen_ids(namespace)
        ids.add(id_)
        self.save_seen_ids(namespace, ids)

    # ── Persistent task queue (graceful degradation) ──────────────────────────

    def enqueue_task(self, task: Dict[str, Any]) -> None:
        """Push a failed/deferred task onto the persistent queue."""
        with self._lock:
            queue = self._read_json(_TASK_QUEUE_FILE)
            tasks: list = queue.get("tasks", [])
            task["queued_at"] = datetime.now().isoformat()
            tasks.append(task)
            queue["tasks"] = tasks
            self._write_json(_TASK_QUEUE_FILE, queue)
        logger.info(f"[memory] Task enqueued: {task.get('id', 'unknown')}")

    def dequeue_tasks(self) -> list:
        """Return and clear all queued tasks."""
        with self._lock:
            queue = self._read_json(_TASK_QUEUE_FILE)
            tasks = queue.get("tasks", [])
            self._write_json(_TASK_QUEUE_FILE, {"tasks": []})
        if tasks:
            logger.info(f"[memory] Dequeued {len(tasks)} persisted tasks.")
        return tasks

    def queue_depth(self) -> int:
        """How many tasks are currently waiting in the persistent queue."""
        return len(self._read_json(_TASK_QUEUE_FILE).get("tasks", []))

    # ── Key/Value store ────────────────────────────────────────────────────────

    def set(self, key: str, value: Any) -> None:
        """Store any JSON-serialisable value under key."""
        with self._lock:
            kv = self._read_json(_KV_STORE_FILE)
            kv[key] = value
            self._write_json(_KV_STORE_FILE, kv)

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve a stored value, returning default if not found."""
        return self._read_json(_KV_STORE_FILE).get(key, default)

    def delete(self, key: str) -> None:
        """Remove a key from the store."""
        with self._lock:
            kv = self._read_json(_KV_STORE_FILE)
            kv.pop(key, None)
            self._write_json(_KV_STORE_FILE, kv)

    # ── Internals ─────────────────────────────────────────────────────────────

    @staticmethod
    def _read_json(path: Path) -> Dict[str, Any]:
        try:
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning(f"[memory] Could not read {path.name}: {exc}")
        return {}

    @staticmethod
    def _write_json(path: Path, data: Dict[str, Any]) -> None:
        """Atomic write via tmp file + rename."""
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        tmp.replace(path)


# Module-level singleton
memory = Memory()
