"""Farmer-facing message catalogue (English + Kinyarwanda).

Every sentence the advisory modules show to farmers lives here, so wording can be
reviewed in one place. The Kinyarwanda was drafted by an AI assistant: have a
native-speaking agronomist review it before real farmers see it.
"""
from pydantic import BaseModel


class Localized(BaseModel):
    """One message in every supported language. `code` lets clients keep their own catalogue."""

    code: str
    en: str
    rw: str


CATALOG: dict[str, dict[str, str]] = {
    # ---- erosion: risk labels -------------------------------------------------
    "erosion.risk.low": {
        "en": "Low erosion risk (gentle slope)",
        "rw": "Ibyago bike by'isuri (ahantu hadahanamye cyane)",
    },
    "erosion.risk.medium": {
        "en": "Medium erosion risk (moderate slope)",
        "rw": "Ibyago biringaniye by'isuri (ahantu hahanamye gato)",
    },
    "erosion.risk.high": {
        "en": "High erosion risk (steep slope)",
        "rw": "Ibyago byinshi by'isuri (ahantu hahanamye cyane)",
    },
    # ---- erosion: advisory headline ------------------------------------------
    "erosion.advisory.high": {
        "en": "Heavy rain is expected on a steep parcel (average slope {slope} degrees). Protect the soil before the rain arrives.",
        "rw": "Imvura nyinshi iteganyijwe ku butaka buhanamye cyane (dogere {slope}). Rinda ubutaka imvura itaragwa.",
    },
    "erosion.advisory.medium": {
        "en": "Heavy rain is expected on a moderately sloping parcel (average slope {slope} degrees). Check your erosion control before the rain.",
        "rw": "Imvura nyinshi iteganyijwe ku butaka buhanamye gato (dogere {slope}). Genzura uko urwanya isuri imvura itaragwa.",
    },
    "erosion.advisory.none": {
        "en": "No heavy rain is forecast in the next 3 days. Use the dry spell to prepare erosion control.",
        "rw": "Nta mvura nyinshi iteganyijwe mu minsi 3 iri imbere. Koresha iki gihe utegura kurwanya isuri.",
    },
    "erosion.advisory.low": {
        "en": "This parcel is gently sloping, so erosion risk is low. Keep the soil covered.",
        "rw": "Ubu butaka ntibuhanamye cyane, ibyago by'isuri ni bike. Gumisha ubutaka butwikiriwe.",
    },
    "erosion.advisory.no_weather": {
        "en": "The rain forecast is unavailable right now, so rain-triggered advice cannot be given. Review the actions below.",
        "rw": "Iteganyagihe ntiboneka ubu, bityo inama zishingiye ku mvura ntizishoboka. Reba ibikorwa biri hepfo.",
    },
    # ---- erosion: triggers ----------------------------------------------------
    "erosion.trigger.rain_daily": {
        "en": "Heavy rain forecast: {value} mm on {date}.",
        "rw": "Imvura nyinshi iteganyijwe: mm {value} ku wa {date}.",
    },
    "erosion.trigger.rain_hourly": {
        "en": "Intense rainfall forecast: {value} mm per hour on {date}.",
        "rw": "Imvura nyinshi cyane mu gihe gito iteganyijwe: mm {value} ku isaha ku wa {date}.",
    },
    "erosion.trigger.meteo": {
        "en": "Meteo Rwanda alert: {event} ({severity}).",
        "rw": "Impuruza ya Meteo Rwanda: {event} ({severity}).",
    },
    # ---- erosion: recommended actions ----------------------------------------
    "erosion.rec.terraces.title": {"en": "Build or repair terraces", "rw": "Tera cyangwa usane amaterasi"},
    "erosion.rec.terraces.detail": {
        "en": "Terraces shorten the slope length and slow runoff on steep land. Repair broken terrace walls before the rains.",
        "rw": "Amaterasi agabanya uburebure amazi anyuramo kandi agatinda umuvuduko wayo ku butaka buhanamye. Subiza ahangiritse imvura itaragwa.",
    },
    "erosion.rec.contour_ridges.title": {"en": "Dig contour ridges", "rw": "Cukura imirwanyasuri"},
    "erosion.rec.contour_ridges.detail": {
        "en": "Dig ridges or ditches along the contour (across the slope, not down it) to catch runoff, and plant grass on them to hold them.",
        "rw": "Cukura imirwanyasuri ikurikiranye n'umurongo w'uburebure bumwe bw'umusozi (itaganyije mu manga) kugira ngo ifate amazi, uyiteremo ibyatsi.",
    },
    "erosion.rec.drainage.title": {"en": "Divert water safely", "rw": "Yobora amazi neza"},
    "erosion.rec.drainage.detail": {
        "en": "Dig a diversion ditch above the field and keep drains open so runoff does not cross your plot.",
        "rw": "Cukura umuferege hejuru y'umurima kugira ngo amazi atawunyuramo, kandi ugumishe imiferege ifunguye.",
    },
    "erosion.rec.cover_crops.title": {"en": "Keep the soil covered", "rw": "Gumisha ubutaka butwikiriwe"},
    "erosion.rec.cover_crops.detail": {
        "en": "Plant cover crops such as legumes, keep crop residues or mulch on bare soil, and avoid tilling just before heavy rain.",
        "rw": "Tera ibimera bitwikira ubutaka nk'ibinyamisogwe, usigeho ibisigazwa by'imyaka cyangwa ibyatsi, kandi wirinde guhinga imvura nyinshi igiye kugwa.",
    },
    "erosion.rec.grass_strips.title": {"en": "Plant grass strips and trees", "rw": "Tera ibyatsi n'ibiti bifata ubutaka"},
    "erosion.rec.grass_strips.detail": {
        "en": "Plant grass or agroforestry trees along field edges and terrace risers to hold the soil.",
        "rw": "Tera ibyatsi cyangwa ibiti bifata ubutaka ku nkengero z'umurima no ku mbibi z'amaterasi.",
    },
    "erosion.rec.maintain.title": {"en": "Maintain soil cover", "rw": "Komeza gutwikira ubutaka"},
    "erosion.rec.maintain.detail": {
        "en": "Avoid leaving soil bare before heavy rain and keep any existing erosion control in good repair.",
        "rw": "Irinde gusiga ubutaka butwikiriye imvura nyinshi itaragwa, kandi ugumishe ibikorwa byo kurwanya isuri bimeze neza.",
    },
    # ---- erosion: notes -------------------------------------------------------
    "erosion.note.resolution": {
        "en": "Slope is estimated from a {res} m elevation grid and can underestimate steep patches inside small plots. Confirm in the field with your sector agronomist.",
        "rw": "Ihanamye ry'ubutaka ryagenwe hakoreshejwe amakuru y'uburebure afite ubunini bwa metero {res}; rishobora kudasobanura neza ahantu hato hahanamye cyane. Emeza n'agronome w'umurenge.",
    },
    "erosion.note.mock": {
        "en": "Elevation data is simulated (development mode). Do not use it for decisions.",
        "rw": "Amakuru y'uburebure ni ay'igerageza. Ntugakoreshe mu gufata ibyemezo.",
    },
    # ---- irrigation: decisions -----------------------------------------------
    "irrigation.skip_rain_tomorrow": {
        "en": "Skip irrigation tonight, rain expected tomorrow ({rain_mm} mm).",
        "rw": "Ntuhire uyu mugoroba, imvura iteganyijwe ejo (mm {rain_mm}).",
    },
    "irrigation.skip_rain_tonight": {
        "en": "Skip irrigation, rain expected tonight ({rain_mm} mm).",
        "rw": "Ntuhire, imvura iteganyijwe uyu mugoroba (mm {rain_mm}).",
    },
    "irrigation.saturated": {
        "en": "The soil is already saturated. Do not irrigate and make sure water can drain away.",
        "rw": "Ubutaka bwuzuye amazi. Ntuhire kandi urebe ko amazi abona aho anyura.",
    },
    "irrigation.wait_rain_48h": {
        "en": "Hold off irrigation for now: {rain_mm} mm of rain is forecast within 48 hours and soil moisture is still adequate.",
        "rw": "Rindira kuhira: imvura ya mm {rain_mm} iteganyijwe mu masaha 48 kandi ubutaka bugifite ubuhehere buhagije.",
    },
    "irrigation.irrigate_light": {
        "en": "Irrigate lightly tonight: the soil is dry and the rain forecast within 48 hours ({rain_mm} mm) may come too late.",
        "rw": "Hira make uyu mugoroba: ubutaka bwumye kandi imvura iteganyijwe mu masaha 48 (mm {rain_mm}) ishobora gutinda.",
    },
    "irrigation.irrigate_tonight": {
        "en": "Irrigate tonight: soil moisture is below the critical level and no significant rain is coming.",
        "rw": "Hira uyu mugoroba: ubuhehere bw'ubutaka buri munsi y'urugero rukenewe kandi nta mvura nyinshi iteganyijwe.",
    },
    "irrigation.monitor": {
        "en": "Soil moisture is getting close to the critical level. Check again tomorrow, and irrigate within 1-2 days if no rain comes.",
        "rw": "Ubuhehere bw'ubutaka buri hafi y'urugero rukenewe. Ongera urebe ejo, kandi uhire mu minsi 1-2 nta mvura iguye.",
    },
    "irrigation.none": {
        "en": "No irrigation needed: soil moisture is adequate.",
        "rw": "Nta mpamvu yo kuhira: ubuhehere bw'ubutaka buhagije.",
    },
    "irrigation.heavy_rain_drain": {
        "en": "Heavy rain is forecast ({rain_mm} mm in 24 hours). Clear drainage ditches before it starts.",
        "rw": "Imvura nyinshi iteganyijwe (mm {rain_mm} mu masaha 24). Sukura imiferege imvura itaragwa.",
    },
    "irrigation.tip_time": {
        "en": "Irrigate in the evening or early morning to reduce evaporation.",
        "rw": "Hira nimugoroba cyangwa mu gitondo kare kugira ngo amazi adashiraho cyane.",
    },
    "irrigation.note.default_texture": {
        "en": "Soil type is assumed to be {texture}. Choose your soil type for better advice.",
        "rw": "Ubwoko bw'ubutaka bwafashwe nka {texture}. Hitamo ubwoko bw'ubutaka bwawe kugira ngo inama irusheho kuba nziza.",
    },
    "irrigation.note.mock_moisture": {
        "en": "Soil moisture is simulated (development mode).",
        "rw": "Ubuhehere bw'ubutaka ni ubw'igerageza.",
    },
}


def say(code: str, **params: object) -> Localized:
    """Render a catalogue entry in every language. Unknown codes are programming errors."""
    entry = CATALOG[code]
    return Localized(code=code, en=entry["en"].format(**params), rw=entry["rw"].format(**params))