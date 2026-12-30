"""HTTP endpoints for the Plant Doctor module."""
import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, NoReturn, get_args

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

import doctor_store
import store
from auth import current_user
from doctor_engine import decide
from doctor_models import (
    AgronomistResponse, CaseOut, EngineInfo, EscalationOut, Location, OutcomeIn,
    QueueItem, Reason, RespondIn,
)
from ejochat import EjoChatClient
from models import CropName, Parcel
from notify import SmsSender, mask_phone, normalize_phone
from peers import MIN_FARMERS, build_peer_card
from plant_kb import ACTION_LABELS, ESCALATION_MESSAGE, REASON_TEXT
from vision import VisionClient, VisionUnavailable

log = logging.getLogger("agri.doctor")

DOCTOR_CROPS = (*get_args(CropName), "tomato")
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_KB", "2048")) * 1024
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(Path(__file__).parent / "uploads" / "plant_cases")))
THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))
# Crops the configured vision model really covers. Change when you swap the model.
MODEL_CROPS = {c.strip() for c in os.getenv("MODEL_CROPS", "maize,potato,tomato").split(",") if c.strip()}
MAX_PER_HOUR = int(os.getenv("DOCTOR_MAX_PER_HOUR", "20"))
ANSWERED_IMAGE_DAYS = int(os.getenv("IMAGE_RETENTION_DAYS", "30"))
ESCALATED_IMAGE_DAYS = int(os.getenv("ESCALATED_IMAGE_RETENTION_DAYS", "180"))
MEDIA_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def fail(status: int, code: str, message: str) -> NoReturn:
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def sniff_image(data: bytes) -> tuple[str, str] | None:
    """Trust the bytes, not the filename or the declared content type."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def agronomist_phones() -> set[str]:
    raw = os.getenv("AGRONOMIST_PHONES", "")
    return {normalize_phone(p) for p in raw.split(",") if p.strip()}


def is_agronomist(user: dict) -> bool:
    return user["phone"] in agronomist_phones() or store.is_agronomist_phone(user["phone"])


def require_agronomist(user: dict = Depends(current_user)) -> dict:
    if not is_agronomist(user):
        fail(403, "not_agronomist", "Agronomist access only")
    return user


def case_from_row(row: dict) -> CaseOut:
    case = CaseOut.model_validate_json(row["data"])
    case.status = row["status"]
    case.outcome = row["outcome"]
    case.outcome_actions = json.loads(row["outcome_actions"] or "[]")
    case.has_image = bool(row["image_path"])
    return case


def persist(case: CaseOut) -> None:
    doctor_store.save_case(
        case.id, case.model_dump_json(), case.status, case.escalation.priority,
        [r.code for r in case.escalation.reasons],
    )


def owned_row(case_id: str, user: dict) -> dict:
    row = doctor_store.get_case(case_id)
    if row is None or row["user_id"] != user["id"]:
        fail(404, "case_not_found", "Case not found")
    return row


async def maintenance_loop() -> None:
    """Daily: forget old photos (data minimisation)."""
    while True:
        try:
            now = datetime.now(timezone.utc)
            names = doctor_store.purge_images(
                (now - timedelta(days=ANSWERED_IMAGE_DAYS)).isoformat(),
                (now - timedelta(days=ESCALATED_IMAGE_DAYS)).isoformat(),
            )
            for name in names:
                (UPLOAD_DIR / name).unlink(missing_ok=True)
            if names:
                log.info("Purged %d old plant photos", len(names))
        except Exception:  # noqa: BLE001
            log.exception("Photo purge failed")
        await asyncio.sleep(24 * 3600)


def make_doctor_router(
    *, vision: VisionClient, ejo: EjoChatClient | None, sms: SmsSender
) -> APIRouter:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    router = APIRouter(prefix="/api/v1", tags=["plant doctor"])

    @router.get("/doctor/config")
    def doctor_config(user: dict = Depends(current_user)) -> dict:
        return {
            "role": "agronomist" if is_agronomist(user) else "farmer",
            "confidence_threshold": THRESHOLD,
            "model_crops": sorted(MODEL_CROPS),
            "max_image_kb": MAX_IMAGE_BYTES // 1024,
            "vision_is_mock": vision.is_mock,
            "peer_min_count": MIN_FARMERS,
            "actions": [{"tag": t, "label": lbl.model_dump()} for t, lbl in ACTION_LABELS.items()],
        }

    @router.post("/diagnose", response_model=CaseOut)
    async def diagnose(
        image: UploadFile = File(...),
        crop: str = Form(...),
        parcel_id: str | None = Form(default=None),
        user: dict = Depends(current_user),
    ) -> CaseOut:
        if crop not in DOCTOR_CROPS:
            fail(422, "crop_invalid", "Unknown crop")
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        if doctor_store.count_recent(user["id"], since) >= MAX_PER_HOUR:
            fail(429, "rate_limited", "Too many photos in the last hour")

        data = await image.read(MAX_IMAGE_BYTES + 1)
        if not data:
            fail(422, "image_required", "No image received")
        if len(data) > MAX_IMAGE_BYTES:
            fail(413, "image_too_large", "Image is too large")
        sniffed = sniff_image(data)
        if sniffed is None:
            fail(415, "image_invalid", "Only JPEG, PNG or WebP images are accepted")
        content_type, ext = sniffed

        location = None
        if parcel_id:
            row = store.get_parcel(parcel_id)
            if row is None or row["user_id"] != user["id"]:
                fail(404, "parcel_not_found", "Parcel not found")
            admin = Parcel.model_validate_json(row["data"]).admin
            location = Location(district=admin.district, sector=admin.sector)

        predictions, vision_status = None, "skipped"
        if crop in MODEL_CROPS:
            try:
                predictions = await vision.classify(data, content_type, crop)
                vision_status = "ok"
            except VisionUnavailable as exc:
                log.warning("Vision unavailable: %s", exc)
                vision_status = "unavailable"

        decision = await decide(crop, predictions, vision_status, threshold=THRESHOLD, ejo=ejo)

        peers = None
        d = decision.diagnosis
        if d and d.disease_key and d.disease_key != "healthy" and location:
            peers = build_peer_card(user["id"], d.disease_key, location.district, location.sector)

        case_id = str(uuid.uuid4())
        reasons = [Reason(code=c, text=REASON_TEXT[c]) for c in decision.reasons]
        escalated = bool(reasons)
        case = CaseOut(
            id=case_id,
            created_at=datetime.now(timezone.utc),
            crop=crop,
            parcel_id=parcel_id,
            location=location,
            status="escalated" if escalated else "answered",
            diagnosis=decision.diagnosis,
            advice=decision.advice,
            predictions=decision.predictions,
            peers=peers,
            escalation=EscalationOut(
                escalated=escalated, priority=decision.priority, reasons=reasons,
                message=ESCALATION_MESSAGE if escalated else None,
            ),
            has_image=True,
            engine=EngineInfo(
                vision=vision.name, model=vision.model, is_mock=vision.is_mock, status=vision_status
            ),
        )

        filename = f"{case_id}.{ext}"
        path = UPLOAD_DIR / filename
        await asyncio.to_thread(path.write_bytes, data)
        try:
            doctor_store.insert_case(case, user["id"], filename)
        except Exception:
            path.unlink(missing_ok=True)
            raise

        log.info(
            "case=%s crop=%s disease=%s conf=%s status=%s reasons=%s vision=%s",
            case_id, crop, d.disease_key if d else None, d.confidence if d else None,
            case.status, decision.reasons, vision_status,
        )
        return case

    @router.get("/diagnoses", response_model=list[CaseOut])
    def list_diagnoses(user: dict = Depends(current_user)) -> list[CaseOut]:
        return [case_from_row(r) for r in doctor_store.list_user_cases(user["id"])]

    @router.get("/diagnoses/{case_id}", response_model=CaseOut)
    def get_diagnosis(case_id: str, user: dict = Depends(current_user)) -> CaseOut:
        return case_from_row(owned_row(case_id, user))

    @router.get("/diagnoses/{case_id}/image")
    def case_image(case_id: str, user: dict = Depends(current_user)):
        row = doctor_store.get_case(case_id)
        if row is None or (row["user_id"] != user["id"] and not is_agronomist(user)):
            fail(404, "case_not_found", "Case not found")
        if not row["image_path"]:
            fail(410, "image_expired", "The photo has been deleted")
        path = (UPLOAD_DIR / row["image_path"]).resolve()
        if UPLOAD_DIR.resolve() not in path.parents or not path.is_file():
            fail(410, "image_expired", "The photo has been deleted")
        return FileResponse(
            path, media_type=MEDIA_TYPES.get(path.suffix, "image/jpeg"),
            headers={"Cache-Control": "private, max-age=3600"},
        )

    @router.post("/diagnoses/{case_id}/outcome", response_model=CaseOut)
    def report_outcome(case_id: str, body: OutcomeIn, user: dict = Depends(current_user)) -> CaseOut:
        owned_row(case_id, user)
        doctor_store.set_outcome(case_id, body.outcome, json.dumps(sorted(set(body.actions))))
        return case_from_row(doctor_store.get_case(case_id))

    @router.post("/diagnoses/{case_id}/escalate", response_model=CaseOut)
    def escalate(case_id: str, user: dict = Depends(current_user)) -> CaseOut:
        case = case_from_row(owned_row(case_id, user))
        if case.escalation.escalated:
            return case
        if not case.has_image:
            fail(410, "image_expired", "The photo has been deleted")
        case.status = "escalated"
        case.escalation = EscalationOut(
            escalated=True, priority="normal",
            reasons=[Reason(code="farmer_request", text=REASON_TEXT["farmer_request"])],
            message=ESCALATION_MESSAGE,
        )
        persist(case)
        return case

    # ---- agronomist side -----------------------------------------------------------
    @router.get("/agronomist/queue", response_model=list[QueueItem])
    def agronomist_queue(
        status: Literal["escalated", "responded", "all"] = "escalated",
        district: str | None = Query(default=None, max_length=4),
        user: dict = Depends(require_agronomist),
    ) -> list[QueueItem]:
        statuses = ("escalated", "responded") if status == "all" else (status,)
        rows = doctor_store.list_queue(statuses, district)
        log.info("Agronomist %s viewed %d case(s)", mask_phone(user["phone"]), len(rows))
        return [QueueItem(**case_from_row(r).model_dump(), farmer_phone=r["phone"]) for r in rows]

    @router.post("/agronomist/cases/{case_id}/respond", response_model=QueueItem)
    async def respond(
        case_id: str, body: RespondIn, user: dict = Depends(require_agronomist)
    ) -> QueueItem:
        row = doctor_store.get_case(case_id)
        if row is None:
            fail(404, "case_not_found", "Case not found")
        case = case_from_row(row)
        if not case.escalation.escalated:
            fail(409, "not_escalated", "This case was not escalated")

        message = body.message.strip()
        case.escalation.response = AgronomistResponse(
            message=message, decision=body.decision,
            confirmed_label=(body.confirmed_label or "").strip() or None,
            responded_at=datetime.now(timezone.utc),
        )
        case.status = "responded"
        persist(case)

        text = f"Agronome yagusubije ku kibazo cy'igihingwa cyawe: {message}"[:300]
        try:
            await sms.send(row["phone"], text)
        except Exception:  # noqa: BLE001 - the reply is saved even if the SMS fails
            log.exception("Could not SMS the farmer for case %s", case_id)
        return QueueItem(**case.model_dump(), farmer_phone=row["phone"])

    return router