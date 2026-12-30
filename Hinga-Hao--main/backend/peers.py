"""Anonymised peer matching: how many nearby farmers had the same problem, and what helped."""
import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone

import doctor_store
from doctor_models import PeerAction, PeerCard, Text
from plant_kb import ACTION_LABELS

MIN_FARMERS = int(os.getenv("PEER_MIN_COUNT", "3"))  # never show smaller groups
MIN_ACTION_COUNT = 2
WINDOW_DAYS = int(os.getenv("PEER_WINDOW_DAYS", "180"))


def _lower_first(s: str) -> str:
    return s[:1].lower() + s[1:]


def _card(level: str, stats: dict) -> PeerCard:
    n, improved = stats["farmers"], stats["improved"]
    counter: Counter[str] = Counter()
    for raw in stats["actions"]:
        counter.update(json.loads(raw or "[]"))
    top = [
        PeerAction(tag=tag, count=c, label=ACTION_LABELS[tag])
        for tag, c in counter.most_common(3)
        if c >= MIN_ACTION_COUNT and tag in ACTION_LABELS
    ]

    months = max(1, round(WINDOW_DAYS / 30))
    place_rw = "mu murenge wawe" if level == "sector" else "mu karere kawe"
    place_en = "in your sector" if level == "sector" else "in your district"
    rw = f"Abahinzi {n} {place_rw} bahuye n'iki kibazo mu mezi {months} ashize."
    en = f"{n} farmers {place_en} had this problem in the last {months} months."
    if improved:
        rw += f" {improved} muri bo bavuze ko cyakize cyangwa cyagabanutse."
        en += f" {improved} of them said it healed or got better."
    if top:
        rw += " Ibyo benshi bakoze: " + ", ".join(_lower_first(a.label.rw) for a in top) + "."
        en += " What most did: " + ", ".join(_lower_first(a.label.en) for a in top) + "."
    return PeerCard(
        level=level, farmers=n, improved=improved, window_days=WINDOW_DAYS,
        message=Text(en=en, rw=rw), top_actions=top,
    )


def build_peer_card(
    user_id: str, disease_key: str, district: str, sector: str
) -> PeerCard | None:
    since = (datetime.now(timezone.utc) - timedelta(days=WINDOW_DAYS)).isoformat()
    for level, sec in (("sector", sector), ("district", None)):
        stats = doctor_store.peer_stats(disease_key, district, sec, user_id, since)
        if stats["farmers"] >= MIN_FARMERS:
            return _card(level, stats)
    return None