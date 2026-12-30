"""Plant-disease image classifiers: Hugging Face serverless API, or a simulated one for development."""
import asyncio
import hashlib
import logging
import os
from typing import Protocol

import httpx
from pydantic import BaseModel

log = logging.getLogger("agri.vision")
HF_BASE = "https://router.huggingface.co/hf-inference/models"


class VisionUnavailable(Exception):
    """The classifier could not give an answer (network, quota, bad token, unknown model...)."""


class Prediction(BaseModel):
    label: str
    score: float


class VisionClient(Protocol):
    name: str
    model: str
    is_mock: bool

    async def classify(
        self, image: bytes, content_type: str, crop_hint: str | None = None
    ) -> list[Prediction]: ...


def _retry_wait(resp: httpx.Response) -> float:
    try:
        return min(max(float(resp.json().get("estimated_time", 8)), 1.0), 20.0)
    except (ValueError, AttributeError, TypeError):
        return 8.0


def _parse(resp: httpx.Response) -> list[Prediction]:
    try:
        data = resp.json()
        if isinstance(data, list) and data and isinstance(data[0], list):
            data = data[0]
        preds = [
            Prediction(label=str(item["label"]), score=float(item["score"]))
            for item in data
            if isinstance(item, dict) and "label" in item and "score" in item
        ]
    except (ValueError, TypeError, KeyError) as exc:
        raise VisionUnavailable("Unexpected response from the vision service") from exc
    if not preds:
        raise VisionUnavailable("The vision service returned no predictions")
    return sorted(preds, key=lambda p: p.score, reverse=True)


class HuggingFaceVisionClient:
    name = "huggingface"
    is_mock = False

    def __init__(self, token: str, url: str, model: str, timeout_s: float = 25.0):
        self._token, self._url, self.model, self._timeout = token, url, model, timeout_s

    async def classify(
        self, image: bytes, content_type: str, crop_hint: str | None = None
    ) -> list[Prediction]:
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": content_type,
            "Accept": "application/json",
            "X-Wait-For-Model": "true",
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = None
            for attempt in range(2):
                try:
                    resp = await client.post(self._url, content=image, headers=headers)
                except httpx.TimeoutException as exc:
                    raise VisionUnavailable("Vision request timed out") from exc
                except httpx.HTTPError as exc:
                    raise VisionUnavailable(f"Vision request failed: {exc}") from exc
                if resp.status_code == 503 and attempt == 0:  # model is loading (cold start)
                    await asyncio.sleep(_retry_wait(resp))
                    continue
                break

        assert resp is not None
        if resp.status_code in (401, 403):
            raise VisionUnavailable(f"Vision API rejected the token (HTTP {resp.status_code})")
        if resp.status_code == 404:
            raise VisionUnavailable("Model not found, or not served by hf-inference (HTTP 404)")
        if resp.status_code == 429:
            raise VisionUnavailable("Vision API rate limit reached (HTTP 429)")
        if resp.status_code >= 400:
            raise VisionUnavailable(f"Vision API error (HTTP {resp.status_code})")
        return _parse(resp)


class MockVisionClient:
    """Repeatable fake results derived from the image bytes. Development only."""

    name = "mock"
    model = "simulated"
    is_mock = True
    LABELS = {
        "maize": ["Corn_(maize)___Common_rust_", "Corn_(maize)___Northern_Leaf_Blight",
                  "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot", "Corn_(maize)___healthy"],
        "potato": ["Potato___Early_blight", "Potato___Late_blight", "Potato___healthy"],
        "tomato": ["Tomato___Bacterial_spot", "Tomato___Early_blight", "Tomato___Late_blight",
                   "Tomato___Leaf_Mold", "Tomato___Septoria_leaf_spot",
                   "Tomato___Spider_mites Two-spotted_spider_mite", "Tomato___Target_Spot",
                   "Tomato___Tomato_Yellow_Leaf_Curl_Virus", "Tomato___Tomato_mosaic_virus",
                   "Tomato___healthy"],
    }

    async def classify(
        self, image: bytes, content_type: str, crop_hint: str | None = None
    ) -> list[Prediction]:
        labels = self.LABELS.get(crop_hint or "", self.LABELS["maize"])
        d = hashlib.sha256(image).digest()
        first = d[0] % len(labels)
        second = (first + 1 + d[1] % (len(labels) - 1)) % len(labels)
        top = 0.55 + (d[2] % 43) / 100  # 0.55 .. 0.97
        runner = top - 0.05 if d[4] % 5 == 0 else min(1 - top, 0.30) * (d[3] % 100) / 100
        return [Prediction(label=labels[first], score=round(top, 3)),
                Prediction(label=labels[second], score=round(max(runner, 0.01), 3))]


def build_vision_client() -> VisionClient:
    token, model, url = os.getenv("HF_TOKEN"), os.getenv("HF_MODEL"), os.getenv("HF_VISION_URL")
    if token and (model or url):
        endpoint = url or f"{HF_BASE}/{model}"
        log.info("Plant vision: Hugging Face model %s", model or endpoint)
        return HuggingFaceVisionClient(token, endpoint, model or endpoint)
    log.warning("HF_TOKEN / HF_MODEL not set: plant diagnosis results are SIMULATED")
    return MockVisionClient()