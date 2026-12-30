from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CaseStatus = Literal["answered", "escalated", "responded"]
Outcome = Literal["resolved", "improved", "no_change", "worse"]
ActionTag = Literal[
    "removed_leaves", "copper_fungicide", "neem", "other_spray",
    "improved_drainage", "change_seed_crop", "expert_advice",
]
ReplyDecision = Literal["advised", "needs_visit", "not_plant_issue"]


class Text(BaseModel):
    """One message in both languages: English for backend logs, Kinyarwanda for farmers."""

    en: str
    rw: str


class PredictionOut(BaseModel):
    label: str
    score: float


class DiagnosisInfo(BaseModel):
    disease_key: str | None = None
    name: Text
    confidence: float
    healthy: bool = False
    critical: bool = False
    tentative: bool = False
    symptoms: Text | None = None


class AdviceOut(BaseModel):
    source: Literal["curated", "ai_unreviewed", "none"]
    summary: Text
    immediate: list[Text] = []
    treatment: list[Text] = []
    prevention: list[Text] = []
    disclaimer: Text


class PeerAction(BaseModel):
    tag: str
    count: int
    label: Text


class PeerCard(BaseModel):
    level: Literal["sector", "district"]
    farmers: int
    improved: int
    window_days: int
    message: Text
    top_actions: list[PeerAction] = []


class Reason(BaseModel):
    code: str
    text: Text


class AgronomistResponse(BaseModel):
    message: str
    decision: ReplyDecision
    confirmed_label: str | None = None
    responded_at: datetime


class EscalationOut(BaseModel):
    escalated: bool = False
    priority: Literal["normal", "high"] = "normal"
    reasons: list[Reason] = []
    message: Text | None = None
    response: AgronomistResponse | None = None


class Location(BaseModel):
    district: str
    sector: str


class EngineInfo(BaseModel):
    vision: str
    model: str
    is_mock: bool
    status: Literal["ok", "unavailable", "skipped"]


class CaseOut(BaseModel):
    id: str
    created_at: datetime
    crop: str
    parcel_id: str | None = None
    location: Location | None = None
    status: CaseStatus
    diagnosis: DiagnosisInfo | None = None
    advice: AdviceOut
    predictions: list[PredictionOut] = []
    peers: PeerCard | None = None
    escalation: EscalationOut
    outcome: Outcome | None = None
    outcome_actions: list[str] = []
    has_image: bool = False
    engine: EngineInfo


class QueueItem(CaseOut):
    farmer_phone: str


class OutcomeIn(BaseModel):
    outcome: Outcome
    actions: list[ActionTag] = Field(default_factory=list, max_length=7)


class RespondIn(BaseModel):
    message: str = Field(min_length=3, max_length=600)
    decision: ReplyDecision
    confirmed_label: str | None = Field(default=None, max_length=80)