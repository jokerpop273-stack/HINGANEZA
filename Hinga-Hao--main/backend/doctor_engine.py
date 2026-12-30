"""Decision engine: raw predictions -> farmer-ready diagnosis, advice and escalation reasons."""
import json
import logging
from dataclasses import dataclass, field

from doctor_models import AdviceOut, DiagnosisInfo, PredictionOut, Text
from ejochat import EjoChatClient, EjoChatError
from plant_kb import (
    DISCLAIMER, DISEASES, FAMILY, GENERIC_IMMEDIATE, GENERIC_SUMMARY, HEALTHY,
    TENTATIVE_TREATMENT, UNKNOWN_SUMMARY, Disease, parse_label,
)
from vision import Prediction

log = logging.getLogger("agri.doctor.engine")
AMBIGUITY_MARGIN = 0.10  # top-1 and top-2 closer than this means "not sure"


@dataclass
class Decision:
    diagnosis: DiagnosisInfo | None
    advice: AdviceOut
    reasons: list[str]
    predictions: list[PredictionOut] = field(default_factory=list)

    @property
    def priority(self) -> str:
        return "high" if "critical_disease" in self.reasons else "normal"


def _curated(disease: Disease, tentative: bool) -> AdviceOut:
    fam = FAMILY[disease.family]
    # When we are unsure, never suggest a chemical.
    treatment = list(TENTATIVE_TREATMENT) if tentative and fam.treatment else list(fam.treatment)
    return AdviceOut(
        source="curated", summary=fam.summary, immediate=list(fam.immediate),
        treatment=treatment, prevention=list(fam.prevention), disclaimer=DISCLAIMER,
    )


def _no_diagnosis(reason: str, preds: list[PredictionOut]) -> Decision:
    advice = AdviceOut(
        source="none", summary=GENERIC_SUMMARY[reason],
        immediate=list(GENERIC_IMMEDIATE), disclaimer=DISCLAIMER,
    )
    return Decision(None, advice, [reason], preds)


def _clean(label: str) -> str:
    return " ".join(label.replace("_", " ").split())


# ---- AI fallback for diseases that are not in the curated knowledge base -------------
def _text(obj) -> Text | None:
    if isinstance(obj, dict) and isinstance(obj.get("rw"), str) and isinstance(obj.get("en"), str):
        if obj["rw"].strip():
            return Text(en=obj["en"].strip()[:300], rw=obj["rw"].strip()[:300])
    return None


def _texts(items) -> list[Text]:
    if not isinstance(items, list):
        return []
    return [t for t in (_text(i) for i in items[:3]) if t]


async def ai_advice(
    ejo: EjoChatClient | None, crop: str, label: str, score: float
) -> AdviceOut | None:
    if ejo is None:
        return None
    prompt = (
        "You are an agronomy assistant for smallholder farmers in Rwanda.\n"
        f"A plant disease classifier suggests a {crop} plant has '{_clean(label)}' "
        f"(confidence {round(score * 100)}%).\n"
        "Write short advice. Reply with ONLY a JSON object, no markdown, in this shape:\n"
        '{"summary":{"rw":"","en":""},"immediate":[{"rw":"","en":""}],'
        '"treatment":[{"rw":"","en":""}],"prevention":[{"rw":"","en":""}]}\n'
        "Rules: simple natural Kinyarwanda; at most 3 items per list; no pesticide doses or brand "
        "names; never recommend banned or restricted pesticides; tell the farmer to ask the sector "
        "agronomist before using any chemical."
    )
    try:
        raw = await ejo.ask(prompt)
        data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
        summary = _text(data.get("summary"))
        if summary is None:
            return None
        return AdviceOut(
            source="ai_unreviewed", summary=summary,
            immediate=_texts(data.get("immediate")), treatment=_texts(data.get("treatment")),
            prevention=_texts(data.get("prevention")), disclaimer=DISCLAIMER,
        )
    except (EjoChatError, ValueError, TypeError, AttributeError) as exc:
        log.warning("AI advice fallback failed: %s", exc)
        return None


async def decide(
    crop: str,
    predictions: list[Prediction] | None,
    vision_status: str,
    *,
    threshold: float,
    ejo: EjoChatClient | None,
) -> Decision:
    preds = [PredictionOut(label=p.label, score=round(p.score, 3)) for p in (predictions or [])[:3]]

    if vision_status == "skipped":
        return _no_diagnosis("crop_not_supported", preds)
    if vision_status == "unavailable" or not predictions:
        return _no_diagnosis("vision_unavailable", preds)

    top = predictions[0]
    parsed = parse_label(top.label)
    if parsed.crop and parsed.crop != crop:
        return _no_diagnosis("crop_mismatch", preds)

    reasons: list[str] = []
    if top.score < threshold:
        reasons.append("low_confidence")
    elif len(predictions) > 1 and top.score - predictions[1].score < AMBIGUITY_MARGIN:
        reasons.append("ambiguous")
    tentative = bool(reasons)

    disease = HEALTHY if parsed.healthy else DISEASES.get(parsed.disease_key or "")
    if disease is None:  # a label we have no reviewed advice for
        reasons.append("unreviewed_advice")
        advice = await ai_advice(ejo, crop, top.label, top.score) or AdviceOut(
            source="none", summary=UNKNOWN_SUMMARY,
            immediate=list(GENERIC_IMMEDIATE), disclaimer=DISCLAIMER,
        )
        name = Text(en=_clean(top.label), rw=_clean(top.label))
        diagnosis = DiagnosisInfo(
            disease_key=None, name=name, confidence=round(top.score, 3), tentative=True,
        )
        return Decision(diagnosis, advice, reasons, preds)

    if disease.critical:
        reasons.append("critical_disease")
    diagnosis = DiagnosisInfo(
        disease_key=disease.key, name=disease.name, confidence=round(top.score, 3),
        healthy=parsed.healthy, critical=disease.critical, tentative=tentative,
        symptoms=None if parsed.healthy else disease.symptoms,
    )
    return Decision(diagnosis, _curated(disease, tentative), reasons, preds)