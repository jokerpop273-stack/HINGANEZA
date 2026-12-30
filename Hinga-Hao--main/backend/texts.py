"""Kinyarwanda alert texts. English meanings are in the comments for reviewers.

IMPORTANT: have a native-speaking agronomist review every sentence before real
farmers receive these. Use a plain ASCII apostrophe (') so SMS stays in the
cheaper GSM-7 encoding.
"""
from datetime import date

LEVEL_LABEL_RW = {
    "watch": "Witegure",  # Be prepared
    "warning": "Impuruza",  # Warning
    "severe": "Impuruza ikomeye",  # Severe warning
}

HAZARD_TITLE_RW = {
    "heavy_rain": "Imvura nyinshi",  # Heavy rain
    "strong_wind": "Umuyaga mwinshi",  # Strong wind
    "erosion": "Isuri y'ubutaka",  # Soil erosion
    "heat": "Ubushyuhe bwinshi",  # High heat
    "slope_erosion": "Isuri ku butaka buhanamye",  # Erosion risk on a sloping parcel
}

PHRASE_RW = {
    "heavy_rain": "imvura nyinshi ({value} mm)",  # heavy rain
    "strong_wind": "umuyaga mwinshi ({value} km/h)",  # strong wind
    "erosion": "ibyago by'isuri y'ubutaka ({value} mm ku isaha)",  # risk of soil erosion
    "heat": "ubushyuhe bwinshi (digiri {value})",  # high heat (degrees)
    "slope_erosion": "ibyago by'isuri ku butaka buhanamye (dogere {value})",  # erosion risk on sloping land (slope in degrees)
}

DAY_RW = {0: "uyu munsi", 1: "ejo", 2: "ejobundi"}  # today, tomorrow, day after tomorrow

HELP_RW = "Ubufasha burenzeho: hamagara agronome w'umurenge wawe."  # More help: call your sector agronomist

ADVICE_RW = {
    "heavy_rain": [
        "Sukura imiferege kugira ngo amazi abone aho anyura.",  # Clean drainage ditches so water can flow
        "Genzura imirwanyasuri n'amaterasi, usane ahangiritse.",  # Check erosion structures/terraces, repair damage
        "Ntugashyire ifumbire cyangwa imiti mbere y'imvura kuko bishobora gutwarwa n'amazi.",  # Don't apply fertilizer/pesticide before rain; it can be washed away
        "Sarura imyaka yeze hakiri kare kandi uyibike ahantu humutse.",  # Harvest ripe crops early, store dry
    ],
    "strong_wind": [
        "Sarura imyaka yeze hakiri kare.",  # Harvest ripe crops early
        "Bika ibikoresho n'umusaruro ahantu hizewe.",  # Keep tools and produce in a safe place
        "Irinde kuba mu murima cyangwa munsi y'ibiti birebire umuyaga uri mwinshi.",  # Avoid field/tall trees in strong wind
        "Shyigikira ibimera birebire ukoresheje inkingi cyangwa ibiti.",  # Support tall plants with poles
    ],
    "erosion": [
        "Cukura umuferege hejuru y'umurima kugira ngo amazi y'imvura ayoborwe hanze yawo.",  # Dig a ditch above the field to divert rainwater
        "Twikira ubutaka butarimo ibimera ukoresheje ibyatsi cyangwa ibisigazwa by'imyaka.",  # Cover bare soil with grass/crop residues
        "Tera ibyatsi bifata ubutaka ku nkengero z'amaterasi.",  # Plant soil-holding grass on terrace edges
        "Irinde guhinga ahahanamye imvura igiye kugwa.",  # Avoid tilling slopes before rain
    ],
    "heat": [
        "Uhire mu gitondo cyangwa nimugoroba.",  # Irrigate in the morning or evening
        "Twikira ubutaka ukoresheje ibyatsi kugira ngo bugumane amazi.",  # Mulch to keep soil water
        "Reba ko amatungo afite amazi ahagije.",  # Check livestock have enough water
    ],
    "slope_erosion": [
        "Tera amaterasi cyangwa usane ahangiritse imvura itaragwa.",  # Build or repair terraces before the rain
        "Cukura imirwanyasuri n'imiferege kugira ngo amazi adatemba mu murima.",  # Dig erosion ditches and drains
        "Twikira ubutaka butarimo ibimera ukoresheje ibyatsi cyangwa ibisigazwa by'imyaka.",  # Cover bare soil
        "Irinde guhinga cyangwa gucukura ubutaka imvura igiye kugwa.",  # Avoid tilling before rain
    ],
}

CROP_ADVICE_RW = {
    ("strong_wind", "banana"): [
        "Shyigikira ibitoki ukoresheje inkingi cyangwa ibiti kugira ngo bitagwa.",  # Support bananas with poles so they don't fall
        "Tera ibiti bikingira umuyaga ku nkengero z'umurima.",  # Plant windbreak trees on field edges
    ],
    ("heavy_rain", "beans"): [
        "Kura amazi ahagaze mu bishyimbo kugira ngo bitabora.",  # Remove standing water from beans so they don't rot
    ],
    ("heavy_rain", "potato"): [
        "Kura amazi ahagaze mu birayi kugira ngo bitabora.",  # Remove standing water from potatoes so they don't rot
    ],
}


def _fmt(value: float) -> str:
    return f"{value:g}"


def _phrase(hazard: str, value: float) -> str:
    """Hazard phrase with the value filled in; unknown hazards get a plain fallback."""
    template = PHRASE_RW.get(hazard)
    if template is None:
        return f"{hazard.replace('_', ' ')} ({_fmt(value)})"
    return template.format(value=_fmt(value))


def day_label(day: date, today: date) -> str:
    offset = (day - today).days
    if offset in DAY_RW:
        return DAY_RW[offset]
    return f"ku itariki {day.day:02d}/{day.month:02d}"  # on date dd/mm


def title_for(hazard: str, level: str) -> str:
    level_label = LEVEL_LABEL_RW.get(level, level)
    hazard_label = HAZARD_TITLE_RW.get(hazard, hazard.replace("_", " ").title())
    return f"{level_label}: {hazard_label}"


def advice_for(hazard: str, crop: str | None) -> list[str]:
    specific = CROP_ADVICE_RW.get((hazard, crop or ""), [])
    general = ADVICE_RW.get(hazard) or [HELP_RW]  # never empty: callers read item [0]
    return (specific + general)[:5]


def build_message(hazard: str, level: str, value: float, when: str, name: str) -> str:
    level_label = LEVEL_LABEL_RW.get(level, level)
    return f"{level_label}: {_phrase(hazard, value)} {when} mu murima wawe ({name})."  # ... in your field


def sms_item(hazard: str, value: float, when: str) -> str:
    return f"{_phrase(hazard, value)} {when}"


def build_sms(name: str, level: str, items: list[str], action: str) -> str:
    label = "IMPURUZA IKOMEYE" if level == "severe" else "IMPURUZA"
    text = f"{label} ({name}): {', '.join(items)}. {action}"
    if len(text) > 300:
        text = text[:300].rsplit(" ", 1)[0]
    return text