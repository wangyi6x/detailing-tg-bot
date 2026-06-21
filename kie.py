"""KIE.ai client для nano-banana-2 (Gemini 2.5 Flash Image Edit).

Stdlib-only (urllib). KIE / Cloudflare банят дефолтный `Python-urllib`
юзер-агент → подменяем на браузерный.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
import urllib.request
from dataclasses import dataclass

log = logging.getLogger(__name__)

UPLOAD_URL = "https://kieai.redpandaai.co/api/file-base64-upload"
API_BASE = "https://api.kie.ai/api/v1"
MODEL = "nano-banana-2"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@dataclass
class KieClient:
    api_key: str
    model: str = MODEL

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "User-Agent": UA,
            "Accept": "application/json",
        }

    def _upload_sync(self, image_bytes: bytes, filename: str) -> str:
        data_uri = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode()
        body = json.dumps({
            "base64Data": data_uri,
            "uploadPath": "detailing-refs",
            "fileName": filename,
        }).encode()
        req = urllib.request.Request(UPLOAD_URL, data=body, method="POST", headers=self._headers())
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read())
        url = (j.get("data") or {}).get("downloadUrl")
        if not url:
            raise RuntimeError(f"KIE upload bad response: {j}")
        return url

    def _create_task_sync(self, prompt: str, ref_urls: list[str]) -> str:
        body = json.dumps({
            "model": self.model,
            "input": {
                "prompt": prompt,
                "image_input": ref_urls,
                "aspect_ratio": "1:1",
                "output_format": "png",
            },
        }).encode()
        req = urllib.request.Request(
            f"{API_BASE}/jobs/createTask", data=body, method="POST", headers=self._headers()
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            j = json.loads(r.read())
        tid = (j.get("data") or {}).get("taskId")
        if not tid:
            raise RuntimeError(f"KIE createTask bad response: {j}")
        return tid

    def _poll_sync(self, task_id: str, max_s: int = 120) -> str | None:
        url = f"{API_BASE}/jobs/recordInfo?taskId={task_id}"
        h = {k: v for k, v in self._headers().items() if k != "Content-Type"}
        start = time.time()
        while time.time() - start < max_s:
            time.sleep(4)
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read())
            d = j.get("data") or {}
            state = d.get("state")
            if state == "success":
                res = json.loads(d.get("resultJson") or "{}")
                urls = res.get("resultUrls") or []
                return urls[0] if urls else None
            if state in ("fail", "failed"):
                log.warning(f"KIE task {task_id} failed: {d.get('failMsg')}")
                return None
        log.warning(f"KIE task {task_id} timeout after {max_s}s")
        return None

    def _download_sync(self, url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()

    async def upload(self, image_bytes: bytes, filename: str) -> str:
        return await asyncio.to_thread(self._upload_sync, image_bytes, filename)

    async def render(self, ref_url: str, prompt: str) -> bytes | None:
        try:
            tid = await asyncio.to_thread(self._create_task_sync, prompt, [ref_url])
            out_url = await asyncio.to_thread(self._poll_sync, tid)
            if not out_url:
                return None
            return await asyncio.to_thread(self._download_sync, out_url)
        except Exception:
            log.exception("KIE render failed")
            return None
