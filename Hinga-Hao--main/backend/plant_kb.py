"""Curated plant-health knowledge base, English + Kinyarwanda.

All advice here is intentionally dose-free. It tells farmers to ask an agronomist or
licensed agro-dealer before using any chemical. The Kinyarwanda was drafted by an AI
assistant: have a native-speaking agronomist review every string before real use.
"""
import re
from dataclasses import dataclass

from doctor_models import Text


def T(en: str, rw: str) -> Text:
    return Text(en=en, rw=rw)


@dataclass(frozen=True)
class Disease:
    key: str
    family: str
    critical: bool
    name: Text
    symptoms: Text


def _d(key, family, critical, name_en, name_rw, sym_en, sym_rw) -> Disease:
    return Disease(key, family, critical, T(name_en, name_rw), T(sym_en, sym_rw))


_DISEASE_LIST = [
    _d("maize_common_rust", "fungal", False,
       "Common rust (maize)", "Common rust y'ibigori",
       "Small reddish-brown raised spots on both sides of the leaf.",
       "Utudomo duto tuzamutse, dufite ibara risa n'ibumba rijya gutukura, ku mpande zombi z'ikibabi."),
    _d("maize_northern_leaf_blight", "fungal", False,
       "Northern leaf blight (maize)", "Northern leaf blight y'ibigori",
       "Long grey-green or tan lesions on the leaves.",
       "Ibibara birebire ku bibabi, bisa n'ibumba cyangwa icyatsi kijimye."),
    _d("maize_gray_leaf_spot", "fungal", False,
       "Gray leaf spot (maize)", "Gray leaf spot y'ibigori",
       "Small rectangular grey-brown spots that follow the leaf veins.",
       "Ibibara bito bifite impande enye, bisa n'ivu cyangwa ibumba, bikurikira imirongo y'ikibabi."),
    _d("potato_early_blight", "fungal", False,
       "Early blight (potato)", "Early blight y'ibirayi",
       "Dark spots with rings, like a target, on older leaves.",
       "Ibibara by'umukara bifite impeta nk'intego ku bibabi bishaje."),
    _d("potato_late_blight", "late_blight", True,
       "Late blight (potato)", "Late blight y'ibirayi",
       "Dark, water-soaked patches that spread fast; white fuzz underneath in damp weather.",
       "Ibibara bitose bisa n'umukara bikwirakwira vuba; munsi y'ikibabi haba ibyubuye byera mu gihe gitose."),
    _d("tomato_bacterial_spot", "bacterial", False,
       "Bacterial spot (tomato)", "Bacterial spot y'inyanya",
       "Small dark spots with a yellow edge on leaves and fruit.",
       "Utubara duto tw'umukara dufite impande z'umuhondo ku bibabi no ku mbuto."),
    _d("tomato_early_blight", "fungal", False,
       "Early blight (tomato)", "Early blight y'inyanya",
       "Dark spots with rings, like a target, on older leaves.",
       "Ibibara by'umukara bifite impeta nk'intego ku bibabi bishaje."),
    _d("tomato_late_blight", "late_blight", True,
       "Late blight (tomato)", "Late blight y'inyanya",
       "Dark, water-soaked patches on leaves and fruit that spread fast.",
       "Ibibara bitose bisa n'umukara ku bibabi no ku mbuto bikwirakwira vuba."),
    _d("tomato_leaf_mold", "fungal", False,
       "Leaf mold (tomato)", "Leaf mold y'inyanya",
       "Yellow patches on top of the leaf and olive-grey mold underneath.",
       "Ibibara by'umuhondo hejuru y'ikibabi, na munsi hakaba ubuhumyo busa n'icyatsi kijimye."),
    _d("tomato_septoria", "fungal", False,
       "Septoria leaf spot (tomato)", "Septoria leaf spot y'inyanya",
       "Many small round spots with grey centres and dark edges.",
       "Utubara duto twinshi tuzengurutse dufite hagati hasa n'ivu n'impande z'umukara."),
    _d("tomato_spider_mites", "mite", False,
       "Spider mites (tomato)", "Spider mites mu nyanya",
       "Tiny yellow dots, fine webbing, leaves turn dry and bronze.",
       "Utudomo duto tw'umuhondo ku bibabi, imikorogoto mito, ibibabi bikuma bigahinduka ibara risa n'iry'umuringa."),
    _d("tomato_target_spot", "fungal", False,
       "Target spot (tomato)", "Target spot y'inyanya",
       "Brown spots with rings on leaves and fruit.",
       "Ibibara by'ibumba bifite impeta ku bibabi no ku mbuto."),
    _d("tomato_yellow_curl", "viral", True,
       "Yellow leaf curl virus (tomato)", "Virusi ya yellow leaf curl mu nyanya",
       "Leaves curl upward, turn yellow, and the plant stays small.",
       "Ibibabi birizinga hejuru bigahinduka umuhondo, kandi igihingwa ntikikura."),
    _d("tomato_mosaic", "viral", True,
       "Mosaic virus (tomato)", "Virusi ya mosaic mu nyanya",
       "Mottled light and dark green patches and twisted leaves.",
       "Ibibabi birimo ibara ry'icyatsi kijimye n'icyoroshye bivanze, kandi bigoramye."),
]
DISEASES: dict[str, Disease] = {d.key: d for d in _DISEASE_LIST}

HEALTHY = Disease(
    "healthy", "healthy", False,
    T("Looks healthy", "Gisa neza"),
    T("No signs of disease seen.", "Nta bimenyetso by'indwara bigaragara."),
)


@dataclass(frozen=True)
class Family:
    summary: Text
    immediate: list[Text]
    treatment: list[Text]
    prevention: list[Text]


_LABEL_LINE = T(
    "Read the label, follow the dose it states, and wear gloves and a mask.",
    "Soma ibyanditse ku ipaki, ukurikize ingano yategetswe, kandi wambare gants n'agapfukamunwa.",
)
_REMOVE_LEAVES = T(
    "Remove the sick leaves and burn them or bury them far from the field.",
    "Kuraho ibibabi birwaye ubitwike cyangwa ubitabe kure y'umurima.",
)
_WASH = T(
    "Wash your hands and tools after touching sick plants.",
    "Karaba intoki n'ibikoresho byawe nyuma yo gukora ku bimera birwaye.",
)
_NEEM = T(
    "Organic option: a neem leaf spray may help if you can get it. It does not replace an agronomist's advice.",
    "Uburyo bw'umwimerere: umuti wa neem (umwarubaini) ushobora gufasha niba uwubonye. Ntusimbura inama ya agronome.",
)

FAMILY: dict[str, Family] = {
    "fungal": Family(
        T("This looks like a fungal leaf disease. It can spread through the field if you do not act.",
          "Ibi bisa n'indwara y'ibibabi iterwa n'ibihumyo. Ishobora gukwirakwira mu murima wose utayikumiriye."),
        [_REMOVE_LEAVES, _WASH,
         T("Water the soil early in the morning, not the leaves.",
           "Hira ku butaka mu gitondo kare, ntuhirire ku bibabi.")],
        [T("If it keeps spreading, ask your sector agronomist or a licensed agro-dealer which fungicide to use (for example a copper-based one).",
           "Niba ikomeje gukwirakwira, baza agronome w'umurenge cyangwa umucuruzi w'imiti wemewe umuti urwanya ibihumyo ukwiye (nk'uw'umuringa)."),
         _LABEL_LINE, _NEEM],
        [T("Rotate crops: do not grow the same crop in the same place every season.",
           "Hinduranya ibihingwa: ntuhinge igihingwa kimwe ahantu hamwe buri gihembwe."),
         T("Plant with enough space so air can move between plants.",
           "Tera ku ntera ikwiye kugira ngo umwuka ugere hagati y'ibimera."),
         T("Use good certified seed that tolerates disease.",
           "Koresha imbuto nziza zemewe kandi zihanganira indwara."),
         T("After harvest, remove or bury infected crop residues.",
           "Nyuma yo gusarura, kuraho cyangwa utabe ibisigazwa by'imyaka birwaye.")],
    ),
    "late_blight": Family(
        T("This looks like late blight. It spreads very fast in cool, wet weather and can destroy a field in days.",
          "Ibi bisa na late blight. Ikwirakwira vuba cyane mu gihe cy'imvura n'ubukonje, ikaba yakwangiza umurima mu minsi mike."),
        [T("Today: pull out the badly infected plants and burn or bury them far away. Do not put them in compost.",
           "Uyu munsi: bumbura ibimera byarwaye cyane ubitwike cyangwa ubitabe kure. Ntubishyire mu ifumbire mborera."),
         T("Do not work in the field when plants are wet; you will spread the disease.",
           "Ntukore mu murima ibimera bitose kuko wakwirakwiza indwara."),
         T("Tell your sector agronomist today.", "Menyesha agronome w'umurenge uyu munsi.")],
        [T("This disease needs a quick response. Ask your agronomist or a licensed agro-dealer for a suitable fungicide and follow the label.",
           "Iyi ndwara ikeneye gukorwaho vuba. Baza agronome cyangwa umucuruzi w'imiti wemewe umuti ukwiye, ukurikize ibyanditse ku ipaki."),
         _LABEL_LINE],
        [T("Use tolerant varieties if you can get them.",
           "Hinga imbuto zihanganira indwara niba ziboneka."),
         T("Do not let water stand in the field; keep drainage ditches open.",
           "Ntureke amazi ahora mu murima; ugumishe imiferege ifunguye."),
         T("Use healthy, certified seed or seedlings.",
           "Koresha imbuto cyangwa ingemwe zizima zemewe.")],
    ),
    "bacterial": Family(
        T("This looks like a bacterial disease. It spreads with water splashes, hands and tools.",
          "Ibi bisa n'indwara iterwa na bagiteri. Ikwirakwizwa n'amazi y'imvura, intoki n'ibikoresho."),
        [_REMOVE_LEAVES,
         T("Do not work among wet plants.", "Ntukore mu bimera bitose."),
         T("Wash tools with soap and water.", "Karaba ibikoresho n'amazi n'isabune.")],
        [T("Bacterial diseases are hard to cure. Copper-based sprays can slow the spread. Ask your agronomist before using them.",
           "Indwara ziterwa na bagiteri ntizoroshye kuvura. Imiti y'umuringa ishobora kugabanya ikwirakwira. Baza agronome mbere yo kuyikoresha."),
         _LABEL_LINE],
        [T("Use disease-free seed and seedlings.", "Koresha imbuto n'ingemwe zitarimo indwara."),
         T("Avoid watering the leaves and working in the field when plants are wet.",
           "Irinde kuhirira ku bibabi no gukora mu murima ibimera bitose."),
         T("Rotate crops.", "Hinduranya ibihingwa.")],
    ),
    "viral": Family(
        T("This looks like a virus disease. No spray cures an infected plant. Insects such as whiteflies, or your hands, spread it.",
          "Ibi bisa n'indwara iterwa na virusi. Nta muti ukiza igihingwa cyamaze kuyirwara. Ikwirakwizwa n'udukoko (nka whiteflies) cyangwa intoki."),
        [T("Pull out infected plants and burn or bury them far from the field.",
           "Bumbura ibimera byarwaye ubitwike cyangwa ubitabe kure y'umurima."),
         _WASH,
         T("Remove weeds around the plants; insects hide in them.",
           "Kuraho ibyatsi bibi bikikije ibimera; udukoko turabicumbikira.")],
        [T("No treatment cures infected plants. Ask your agronomist how to control the insects that spread the virus.",
           "Nta muti ukiza ibimera byarwaye. Baza agronome uko warwanya udukoko dukwirakwiza virusi.")],
        [T("Use clean seedlings from a trusted nursery.",
           "Koresha ingemwe nzima ziturutse ku ihingiro ryizewe."),
         T("Cover seedlings with a fine net if you can.",
           "Funika ingemwe ukoresheje inzitiramubu nto niba ubishoboye."),
         T("Rotate crops and keep the field clean.",
           "Hinduranya ibihingwa kandi ugumishe umurima usukuye.")],
    ),
    "mite": Family(
        T("This looks like damage from spider mites, tiny pests that thrive in hot, dry weather.",
          "Ibi bisa n'ibyangijwe na spider mites, udukoko duto cyane twiyongera mu gihe cy'izuba n'ubushyuhe."),
        [T("Remove the most damaged leaves.", "Kuraho ibibabi byangiritse cyane."),
         T("Water plants early in the morning; dry stress makes mites worse.",
           "Hira ibimera mu gitondo kare; kubura amazi bituma udukoko twiyongera."),
         T("Rinse the underside of leaves with water if you can.",
           "Kaba munsi y'ibibabi ukoresheje amazi niba ubishoboye.")],
        [T("Ask your agronomist for a product made for mites. Ordinary insecticides can kill the helpful insects that eat mites.",
           "Baza agronome umuti urwanya spider mites by'umwihariko. Imiti isanzwe y'udukoko ishobora kwica udukoko dufasha turya mites."),
         _NEEM],
        [T("Keep plants well watered and mulched.",
           "Gumisha ibimera bifite amazi ahagije kandi ubitwikire ibyatsi (mulch)."),
         T("Check the underside of leaves every week.",
           "Genzura munsi y'ibibabi buri cyumweru.")],
    ),
    "healthy": Family(
        T("Your plant looks healthy. Keep checking it every week.",
          "Igihingwa cyawe gisa nk'icyiza. Komeza ukigenzure buri cyumweru."),
        [], [],
        [T("Take a new photo if you see spots, curling or wilting.",
           "Fata ifoto nshya nubona ibibara, ibibabi birizinga cyangwa bigahwera."),
         T("Keep the field clean and rotate crops.",
           "Gumisha umurima usukuye kandi uhinduranye ibihingwa.")],
    ),
}

# Safe fallbacks when there is no usable diagnosis.
GENERIC_SUMMARY: dict[str, Text] = {
    "crop_not_supported": T(
        "Our photo tool cannot diagnose this crop yet. We sent your photo to an agronomist.",
        "Igikoresho cyacu cy'amafoto ntikiragera ku gusuzuma iki gihingwa. Ifoto yawe yoherejwe ku agronome."),
    "vision_unavailable": T(
        "The diagnosis service is not available right now. We sent your photo to an agronomist.",
        "Serivisi yo gusuzuma ntiboneka ubu. Ifoto yawe yoherejwe ku agronome."),
    "crop_mismatch": T(
        "The photo does not look like the crop you chose, so we cannot trust the result. An agronomist will check it.",
        "Ifoto ntisa n'igihingwa wahisemo, bityo ntitwizeye igisubizo. Agronome azayisuzuma."),
}
UNKNOWN_SUMMARY = T(
    "We do not have expert-reviewed advice for this disease yet. An agronomist will help you.",
    "Nta nama zisuzumwe n'umuhanga dufite kuri iyi ndwara. Agronome azagufasha.")
GENERIC_IMMEDIATE = [
    T("Meanwhile: keep sick plants apart if you can, do not spray chemicals before getting advice, and keep your phone on.",
      "Muri iki gihe: shyira ukwayo ibimera birwaye niba ubishoboye, wirinde guterera umuti mbere y'inama, kandi ugumishe telefone yawe ifunguye."),
]
TENTATIVE_TREATMENT = [
    T("We are not sure about this result, so do not spray anything yet. Ask your agronomist first.",
      "Kubera ko tutizeye neza iki gisubizo, ntugatere umuti utarabaza agronome."),
]
DISCLAIMER = T(
    "This is basic advice from a computer tool, not a final diagnosis. Ask an agronomist before using any chemical.",
    "Izi ni inama z'ibanze zitangwa na mudasobwa, si isuzuma rya nyuma. Baza agronome mbere yo gukoresha umuti uwo ari wo wose.")
ESCALATION_MESSAGE = T(
    "Your photo, your location (sector) and your phone number were sent to an agronomist to check. They will reply in the app or by SMS.",
    "Ifoto yawe, aho uri (umurenge) na nimero yawe ya telefone byoherejwe ku agronome ngo abisuzume. Azagusubiza muri porogaramu cyangwa kuri SMS.")

REASON_TEXT: dict[str, Text] = {
    "low_confidence": T("The tool is not sure enough about this result.", "Igikoresho nticyizeye bihagije kuri iki gisubizo."),
    "ambiguous": T("Two diseases look very similar in this photo.", "Indwara ebyiri zisa cyane kuri iyi foto."),
    "critical_disease": T("This disease can destroy a crop quickly.", "Iyi ndwara ishobora kwangiza igihingwa vuba."),
    "crop_not_supported": T("The tool does not cover this crop yet.", "Igikoresho ntikiragera kuri iki gihingwa."),
    "crop_mismatch": T("The photo does not match the selected crop.", "Ifoto ntihuye n'igihingwa cyatoranyijwe."),
    "vision_unavailable": T("The diagnosis service was not available.", "Serivisi yo gusuzuma ntiyari ihari."),
    "unreviewed_advice": T("Advice for this disease has not been reviewed by an expert yet.", "Inama kuri iyi ndwara ntiragenzurwa n'umuhanga."),
    "farmer_request": T("The farmer asked for an expert.", "Umuhinzi yasabye agronome."),
}

# Neutral wording (infinitives) so it reads well in the form and in peer cards.
ACTION_LABELS: dict[str, Text] = {
    "removed_leaves": T("Removing sick leaves", "Gukuraho ibibabi birwaye"),
    "copper_fungicide": T("Using a copper-based spray", "Gukoresha umuti w'umuringa"),
    "neem": T("Using neem spray", "Gukoresha neem (umwarubaini)"),
    "other_spray": T("Using another spray", "Gukoresha undi muti"),
    "improved_drainage": T("Improving drainage", "Gutunganya imiferege n'amazi"),
    "change_seed_crop": T("Changing seed or crop", "Guhindura imbuto cyangwa igihingwa"),
    "expert_advice": T("Asking an agronomist", "Kubaza agronome"),
}

# ---- model label parsing -------------------------------------------------------
CROP_WORDS = {
    "corn": "maize", "maize": "maize", "potato": "potato", "tomato": "tomato",
    "cassava": "cassava", "banana": "banana", "bean": "beans", "beans": "beans",
    "coffee": "coffee", "rice": "rice", "sorghum": "sorghum",
}
OTHER_CROP_WORDS = {
    "apple", "blueberry", "cherry", "grape", "orange", "peach", "pepper",
    "raspberry", "soybean", "squash", "strawberry",
}
DISEASE_PATTERNS: dict[str, list[tuple[str, str]]] = {
    "maize": [("common rust", "common_rust"), ("northern", "northern_leaf_blight"),
              ("gray leaf", "gray_leaf_spot"), ("cercospora", "gray_leaf_spot")],
    "potato": [("early blight", "early_blight"), ("late blight", "late_blight")],
    "tomato": [("bacterial spot", "bacterial_spot"), ("early blight", "early_blight"),
               ("late blight", "late_blight"), ("leaf mold", "leaf_mold"),
               ("septoria", "septoria"), ("spider", "spider_mites"),
               ("target spot", "target_spot"), ("yellow leaf curl", "yellow_curl"),
               ("mosaic", "mosaic")],
}


@dataclass(frozen=True)
class ParsedLabel:
    crop: str | None
    disease_key: str | None
    healthy: bool


def parse_label(label: str) -> ParsedLabel:
    """Understands labels like 'Tomato___Late_blight' or 'Corn_(maize)___Common_rust_'."""
    text = " ".join(re.findall(r"[a-z0-9]+", label.lower()))
    crop = next((c for w, c in CROP_WORDS.items() if re.search(rf"\b{w}\b", text)), None)
    if crop is None and any(re.search(rf"\b{w}\b", text) for w in OTHER_CROP_WORDS):
        crop = "other_crop"
    healthy = bool(re.search(r"\bhealthy\b", text))
    key = None
    if crop in DISEASE_PATTERNS and not healthy:
        for needle, name in DISEASE_PATTERNS[crop]:
            if needle in text:
                key = f"{crop}_{name}"
                break
    return ParsedLabel(crop, key, healthy)