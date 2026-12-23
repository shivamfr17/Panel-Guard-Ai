"""Transport-independent companion job queue; desktop integration required."""
from __future__ import annotations

import io
import secrets
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageOps

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 20_000_000


class MobileJobs:
    def __init__(self, inspect_image, max_jobs=16):
        if max_jobs < 1:
            raise ValueError("max_jobs must be positive")
        self._inspect = inspect_image
        self._limit = max_jobs
        self._jobs = OrderedDict()
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._token = secrets.token_urlsafe(32)

    @property
    def session_token(self):
        return self._token

    def _authorize(self, token):
        if not isinstance(token, str) or not secrets.compare_digest(token, self._token):
            raise PermissionError("Invalid session")

    def submit(self, token, payload):
        self._authorize(token)
        if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_BYTES:
            raise ValueError("Invalid image size")
        with Image.open(io.BytesIO(payload)) as image:
            if image.format not in ("JPEG", "PNG", "WEBP"):
                raise ValueError("Unsupported image format")
            if image.width * image.height > MAX_PIXELS:
                raise ValueError("Image dimensions exceed limit")
            normalized = ImageOps.exif_transpose(image).convert("RGB")
            buffer = io.BytesIO()
            normalized.save(buffer, format="JPEG", quality=90)
        with self._lock:
            if len(self._jobs) >= self._limit:
                finished = next((k for k,v in self._jobs.items()
                                 if v["status"] in ("complete", "failed")), None)
                if finished is None:
                    raise RuntimeError("Inspection queue is full")
                del self._jobs[finished]
            job_id = secrets.token_urlsafe(18)
            self._jobs[job_id] = {"status": "queued"}
            try:
                self._pool.submit(self._run, job_id, buffer.getvalue())
            except RuntimeError:
                del self._jobs[job_id]
                raise
        return job_id

    def _run(self, job_id, image):
        with self._lock:
            self._jobs[job_id] = {"status": "processing"}
        try:
            result = self._inspect(image)
            if not isinstance(result, dict):
                raise TypeError("Inspection must return a result dictionary")
            state = {"status": "complete", "result": result}
        except Exception:
            state = {"status": "failed", "error": "Desktop inspection failed; check desktop diagnostics."}
        with self._lock:
            self._jobs[job_id] = state

    def status(self, token, job_id):
        self._authorize(token)
        with self._lock:
            return dict(self._jobs[job_id])

    def close(self):
        self._pool.shutdown(wait=True)
