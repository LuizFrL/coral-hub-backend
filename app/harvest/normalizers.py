"""
Normalizers for mapping external taxonomy (Submission Searcher, White Belt Club)
to the Coral Hub internal schema.

Internal enums:
  position:       guard | halfguard | mount | back | side | standing | turtle
  technique_type: sweep | submission | pass | escape | takedown | other
  modality:       gi | nogi | lutallivre | any
  belt_level:     white | blue | purple | brown | black | any
  attack_defense: attack | defense | both
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Position detection — checks slug + title for position keywords
# (most specific rules first to avoid false matches)
# ---------------------------------------------------------------------------

_POSITION_RULES: list[tuple[list[str], str]] = [
    # Back
    (["rear-naked", "back-take", "back-control", "back-mount", "from-the-back",
      "from-back", "hooks-in", "seatbelt", "body-triangle", "rear-choke",
      "bow-and-arrow", "crucifix", "ezekiel-from-the-back"], "back"),
    # Mount
    (["s-mount", "high-mount", "low-mount", "technical-mount", "from-mount",
      "mounted-", "bottom-mount", "top-mount", "from-the-mount"], "mount"),
    # Half guard
    (["half-guard", "half guard", "deep-half", "lockdown", "from-half",
      "half-guard-bottom", "half-guard-top"], "halfguard"),
    # Side control / north-south / kesa / knee-on-belly
    (["side-control", "north-south", "kesa-gatame", "scarf-hold",
      "knee-on-belly", "knee-on-chest", "modified-scarf",
      "from-side-control", "from-north-south"], "side"),
    # Turtle
    (["turtled-opponent", "top-turtle", "bottom-turtle", "clock-choke",
      "clock-position", "spiral-ride", "from-turtle"], "turtle"),
    # Standing / takedowns / clinch
    (["from-standing", "collar-tie", "russian-tie", "sacrifice-throw",
      "osoto-gari", "uchi-mata", "double-leg", "single-leg",
      "ankle-pick", "foot-sweep", "wrestling-takedown", "bjj-takedown",
      "gi-takedown", "from-clinch", "snap-down", "suplex"], "standing"),
    # Guard (broad — must come after more specific guards)
    (["closed-guard", "open-guard", "butterfly-guard", "butterfly guard",
      "de-la-riva", "spider-guard", "x-guard", "rubber-guard", "lasso-guard",
      "squid-guard", "worm-guard", "z-guard", "lapel-guard", "sit-up-guard",
      "shin-to-shin", "reverse-de-la-riva", "rdlr", "50-50",
      "ashi-garami", "inside-sankaku", "honey-hole", "outside-sankaku",
      "leg-entanglement", "from-guard", "collar-and-sleeve", "guard"], "guard"),
]


def detect_position(slug: str, title: str) -> str | None:
    text = (slug + " " + title).lower().replace("_", "-")
    for keywords, position in _POSITION_RULES:
        if any(kw in text for kw in keywords):
            return position
    return None


# ---------------------------------------------------------------------------
# Technique type detection
# ---------------------------------------------------------------------------

_SUBMISSION_KW = [
    "choke", "strangle", "armbar", "arm-bar", "arm-lock", "arm-triangle",
    "kimura", "americana", "heel-hook", "toe-hold", "kneebar", "ankle-lock",
    "triangle", "guillotine", "omoplata", "darce", "brabo", "anaconda",
    "gogoplata", "calf-slicer", "bicep-slicer", "papercutter", "paper-cutter",
    "north-south-choke", "ezekiel", "rnc", "rear-naked", "bow-and-arrow",
    "wrist-lock", "wristlock", "shoulder-lock", "neck-crank",
    "compression-lock", "submission", "banana-split", "tarikoplata",
    "baratoplata", "monoplata", "twister", "estima-lock", "mir-lock",
]
_SWEEP_KW = [
    "sweep", "reversal", "elevator", "balloon-sweep", "tripod-sweep",
    "pendulum-sweep", "waiter-sweep", "flower-sweep", "overhead-sweep",
    "kimura-trap-sweep", "bear-trap", "technical-stand-up-sweep",
]
_PASS_KW = [
    "guard-pass", "passing", "toreando", "bullfighter", "leg-weave",
    "stack-pass", "long-step", "knee-slice", "knee-drive", "double-under",
    "over-under-pass", "leg-drag", "slide-by", "folding-pass", "smash-pass",
]
_TAKEDOWN_KW = [
    "takedown", "seoi-nage", "harai-goshi", "tai-otoshi", "tomoe-nage",
    "ankle-pick", "double-leg", "single-leg", "bjj-takedown",
    "wrestling-takedown", "suplex", "lat-drop", "collar-drag",
    "leg-hook-takedown", "hip-throw",
]
_ESCAPE_KW = [
    "escape", "guard-recovery", "guard-retention", "elbow-escape",
    "frame-and-hip", "granby", "shrimp", "bridge-and-roll", "upa",
    "ghost-escape", "rolling-escape", "inverting-to-retain",
    "knee-on-belly-escape", "foot-on-hip-escape",
]


def detect_technique_type(slug: str, title: str) -> str:
    text = (slug + " " + title).lower().replace("_", "-")
    if any(kw in text for kw in _ESCAPE_KW):
        return "escape"
    if any(kw in text for kw in _TAKEDOWN_KW) and "sweep" not in text:
        return "takedown"
    if any(kw in text for kw in _PASS_KW):
        return "pass"
    if any(kw in text for kw in _SWEEP_KW):
        return "sweep"
    if any(kw in text for kw in _SUBMISSION_KW):
        return "submission"
    return "other"


# ---------------------------------------------------------------------------
# Modality detection
# ---------------------------------------------------------------------------

def detect_modality(slug: str, title: str, extra: list[str] | None = None) -> str:
    text = " ".join([slug, title] + (extra or [])).lower().replace("_", "-")
    if any(x in text for x in ["no-gi", "nogi", "no gi"]):
        return "nogi"
    if any(x in text for x in ["luta-livre", "luta livre", "lutalivre"]):
        return "lutallivre"
    if "mma" in text:
        return "any"
    gi_markers = [
        "collar-choke", "lapel-choke", "gi-choke", "gi-based", "gi-tail",
        "belt-grab", "sleeve-grip", "gi-takedown", "ezekiel-choke-gi", "clock-choke",
    ]
    if any(m in text for m in gi_markers):
        return "gi"
    judo_slugs = [
        "seoi-nage", "uchi-mata", "osoto-gari", "harai-goshi",
        "tai-otoshi", "tomoe-nage", "ippon-seoi",
    ]
    if any(j in text for j in judo_slugs):
        return "gi"
    return "any"


# ---------------------------------------------------------------------------
# Attack / Defense detection
# ---------------------------------------------------------------------------

# Palavras de INTENÇÃO de defesa — confirmadas pelo corpus (4.805 títulos).
# NÃO incluir nomes de técnicas (choke, armbar...) pois aparecem em ambos contextos.
_DEFENSE_KW = [
    # explícito
    "defense", "defence", "defenses", "defences",
    "defending", "defend", "defensive",
    # escape / fuga
    "escape", "escaping", "escapes",
    # counter / resposta
    "counter", "countering", "counters",
    # retenção / recuperação
    "retention", "recovery",
    # sobrevivência
    "survive", "survival",
    # contexto adversarial
    "against",
    # evitar / superar
    "avoid", "overcome",
    # padrões compostos do corpus
    "bottom-responses", "guard-break-responses", "tight-turtle-defensive",
]

# Palavras de INTENÇÃO de ataque — apenas intenção explícita, sem nomes de técnicas.
# Nomes de técnicas (choke, armbar, kimura...) são ambíguos e ficam de fora.
_ATTACK_KW = [
    "attack", "attacks", "attacking",
    "offense", "offence",
    "finish", "finishing", "finishes",
    "setup", "setups",
    "execute", "executing", "executes",
    "hunt", "hunting",
    "entry",
]


def detect_attack_defense(slug: str, title: str) -> str:
    text = (slug + " " + title).lower()
    is_def = any(kw in text for kw in _DEFENSE_KW)
    is_att = any(kw in text for kw in _ATTACK_KW)
    if is_def and is_att:
        return "both"
    if is_def:
        return "defense"
    if is_att:
        return "attack"
    # Sem marcadores explícitos: técnicas de BJJ são majoritariamente ataques
    return "attack"


# ---------------------------------------------------------------------------
# Belt level mapping  (SS uses: white, blue, purple, brown, black, n-a)
# ---------------------------------------------------------------------------

_BELT_MAP: dict[str, str] = {
    "white": "white", "blue": "blue", "purple": "purple",
    "brown": "brown", "black": "black", "n-a": "any",
}


def normalize_belt_level(raw: str | None) -> str:
    return _BELT_MAP.get((raw or "").lower().strip(), "any")


# ---------------------------------------------------------------------------
# Duration parser  PT00:15:22S → seconds
# ---------------------------------------------------------------------------

def parse_duration(raw: str | None) -> int | None:
    if not raw:
        return None
    m = re.match(r"PT(\d+):(\d+):(\d+)S", raw)
    if m:
        h, mins, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return h * 3600 + mins * 60 + s
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", raw)
    if m:
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
    return None


# ---------------------------------------------------------------------------
# YouTube ID extractor
# ---------------------------------------------------------------------------

_YT_RE = re.compile(
    r"(?:youtube\.com/embed/|youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})"
)


def extract_youtube_id(url: str | None) -> str | None:
    if not url:
        return None
    m = _YT_RE.search(url)
    return m.group(1) if m else None
