"""Work types: one plain-wording list shared by the rate miner, the BOQ reader and the scorer.

Each type: regex over activity / BOQ wording, the unit family it is measured in, its phase, and its order in a building job.
Order is a default only; the learnt links from real schedules replace it where they have evidence.
"""
import re

UNITS = {"m3": "m3", "m³": "m3", "cum": "m3", "cu.m": "m3", "cbm": "m3",
         "m2": "m2", "m²": "m2", "sqm": "m2", "sq.m": "m2",
         "m": "m", "lm": "m", "rm": "m", "ml": "m", "lin.m": "m",
         "ea": "nr", "no": "nr", "nr": "nr", "nos": "nr", "number": "nr", "pcs": "nr", "pc": "nr", "set": "nr", "unit": "nr", "each": "nr",
         "un": "nr", "und": "nr", "ud": "nr", "u": "nr", "cj": "nr", "conj": "nr", "pç": "nr", "pc.": "nr", "jg": "nr",  # pt / es
         "ton": "t", "t": "t", "tons": "t", "tonne": "t", "t(fe)": "t", "kg": "kg"}


def unit_of(u):
    return UNITS.get((u or "").strip().lower().rstrip("."), "")


# (type, phase, order, unit family, regex). First match wins, so specific before general.
TYPES = [
    ("site_running", "running", 0, "", r"site running|supervision|site staff|site overhead|canteiro|administra"),
    ("mobilisation", "preliminaries", 1, "", r"mobili[sz]|site ?(setup|establish)|hoarding"),
    ("excavation", "substructure", 10, "m3", r"excavat|\bcut\b|earth ?work"),
    ("blinding", "substructure", 15, "m3", r"blinding|lean concrete|plain concrete|\bpcc\b"),
    ("waterproofing", "substructure", 25, "m2", r"water ?proof|bitumen|membrane|damp ?proof"),
    ("footing", "substructure", 20, "m3", r"footing|foundation|raft|pile cap|isolated|\bstrip f"),
    ("tie_beam", "substructure", 22, "m3", r"tie ?beam|ground beam|grade beam|plinth"),
    ("neck_column", "substructure", 21, "m3", r"neck col|stub col|short col"),
    ("backfill", "substructure", 30, "m3", r"back ?fill|fill(ing)? (up|under|to)|compact"),
    ("sog", "substructure", 35, "m3", r"slab on grade|\bsog\b|ground slab|ground floor slab"),
    ("column", "superstructure", 40, "m3", r"column|\bcol\b|shear wall|core wall"),
    ("slab", "superstructure", 45, "m3", r"slab|beam|stair|deck|roof concrete|r\.?c\.? ?roof"),
    ("rebar", "superstructure", 44, "t", r"rebar|reinforce|steel bar"),
    ("formwork", "superstructure", 43, "m2", r"formwork|shutter"),
    ("steel_frame", "superstructure", 46, "t", r"steel (frame|structure)|structural steel|estrutura met"),
    ("roof", "envelope", 52, "m2", r"roof(ing)?(?! concrete)|cobertura|telha"),
    ("masonry", "envelope", 50, "m2", r"masonry|block ?work|brick|partition wall|\bblock\b"),
    ("plaster", "finishes", 60, "m2", r"plaster|render"),
    ("screed", "finishes", 62, "m2", r"screed"),
    ("tiling", "finishes", 70, "m2", r"tile|tiling|ceramic|porcelain|marble|granite|skirting|flooring"),
    ("painting", "finishes", 80, "m2", r"paint"),
    ("ceiling", "finishes", 72, "m2", r"ceiling|gypsum"),
    ("doors", "finishes", 75, "nr", r"\bdoor"),
    ("windows", "finishes", 65, "nr", r"window|glazing|aluminium"),
    ("joinery", "finishes", 78, "nr", r"kitchen|cabinet|joinery|wardrobe"),
    ("drainage_pipe", "services", 26, "m", r"drain|sewer|soil pipe|waste pipe|manhole|septic"),
    ("water_pipe", "services", 55, "m", r"water (supply|pipe)|hot ?& ?cold|ppr|potable"),
    ("hvac", "services", 66, "nr", r"a/?c\b|hvac|split unit|air ?cond|duct|chiller|fcu"),
    ("sanitary", "services", 82, "nr", r"sanitary|water closet|\bwc\b|basin|sink|shower"),
    ("water_heater", "services", 83, "nr", r"water heater|geyser"),
    ("conduit", "services", 47, "m", r"conduit"),
    ("wiring", "services", 64, "m", r"wiring|cabl"),
    ("light_fixture", "services", 84, "nr", r"light|lumin"),
    ("wiring_device", "services", 85, "nr", r"switch|socket|outlet|isolator|wiring (device|accessor)"),
    ("panel_board", "services", 81, "nr", r"panel|\bdb\b|smdb|distribution board|switchgear"),
    ("fire", "services", 68, "nr", r"fire|sprinkler|hydrant|extinguisher|inc[eê]ndio|hidrante"),
    ("data", "services", 67, "m", r"data|telecom|structured cabl|cabeamento"),
    ("lightning", "services", 69, "m", r"lightning|spda|descargas"),
    ("gas", "services", 71, "m", r"gas|g[aá]s comb"),
    ("tank", "services", 63, "nr", r"water tank|reservat|treatment unit|tratamento"),
    ("external_paving", "external", 86, "m2", r"external paving|road|asphalt|kerb|cal[cç]ada|pavimenta[cç][aã]o externa"),
    ("fence", "external", 87, "m", r"fence|boundary wall|muro"),
    ("landscape", "external", 88, "m2", r"landscap|paisag|planting"),
    ("testing", "handover", 90, "", r"test(ing)?|commission|snag|handover|inspection"),
]
RE = [(k, ph, o, u, re.compile(p, re.I)) for k, ph, o, u, p in TYPES]
INFO = {k: {"phase": ph, "order": o, "unit": u} for k, ph, o, u, _ in RE}


from functools import lru_cache


@lru_cache(maxsize=None)
def _classify(s):
    for k, _, _, _, r in RE:
        if r.search(s):
            return k
    return ""


def classify(*texts):
    return _classify(" ".join(t for t in texts if t))


def _old_classify(*texts):
    s = " ".join(t for t in texts if t)
    for k, _, _, _, r in RE:
        if r.search(s):
            return k
    return ""
