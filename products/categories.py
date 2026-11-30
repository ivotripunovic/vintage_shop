"""
Categories on the listing form: the grouped choices for the select, and the
data for the two-step picker with suggestions (static/js/category-picker.js).
"""

import re
import unicodedata
from collections import Counter, defaultdict

from .models import ProductCategory

# Extra words per category slug, as normalized stems (see normalize): a title
# word matches when it starts with one, so "lamp" covers lampa, lampe, lampu.
# A stem ending in "$" matches only the whole word (sat$: not satelit); short
# stems must be whole words, or they match far too much.
# The category's own name words count too. Slugs missing from the database
# (renamed in admin) are ignored.
CATEGORY_KEYWORDS = {
    "moda-garderoba-zenska": [
        "zensk",
        "haljin",
        "suknj",
        "bluz",
        "jakn",
        "kaput",
        "dzemper",
        "pantalon",
        "farmerk",
        "majic",
        "kosulj",
        "sako",
        "bunda",
        "prsluk",
        "kombinezon",
    ],
    "moda-garderoba-muska": [
        "musk",
        "jakn",
        "kaput",
        "odel",
        "kosulj",
        "dzemper",
        "pantalon",
        "farmerk",
        "majic",
        "sako",
        "prsluk",
        "kravat",
    ],
    "moda-obuca": [
        "cipel",
        "cizm",
        "patik",
        "sandal",
        "papuc",
        "stikl",
        "mokasin",
        "obuc",
    ],
    "moda-aksesoari-i-nakit": [
        "tasn",
        "torb",
        "novcanik",
        "kais",
        "sal$",
        "marama",
        "sesir",
        "kapa",
        "naocar",
        "ogrlic",
        "narukvic",
        "prsten",
        "mindjus",
        "bros",
        "lancic",
        "privez",
        "rukavic",
    ],
    "moda-dizajnerski-komadi": [
        "dizajner",
        "gucci",
        "prada",
        "chanel",
        "dior",
        "versace",
        "armani",
        "louis",
        "vuitton",
        "burberry",
        "hermes",
    ],
    "kuca-kuhinja-trpezarija-porcelan-i-keramika": [
        "porcelan",
        "keramik",
        "tanjir",
        "soljic",
        "solj",
        "cajnik",
        "bokal",
        "vaza",
        "vaze",
        "zdel",
        "rosenthal",
    ],
    "kuca-kuhinja-trpezarija-case-i-servisi": [
        "casa",
        "case",
        "servis",
        "pehar",
        "bokal",
        "krigl",
    ],
    "kuca-kuhinja-trpezarija-escajg": [
        "escajg",
        "pribor",
        "kasik",
        "viljusk",
        "noz$",
        "nozev",
        "nozev",
    ],
    "kuca-kuhinja-trpezarija-kristal": ["kristal", "bohemia", "brusen"],
    "kuca-rasveta-stone-lampe": ["lamp", "abazur", "stona", "stoni"],
    "kuca-rasveta-lusteri": ["luster", "plafonjer", "visilic"],
    "kuca-rasveta-industrijska-rasveta": ["industrij", "reflektor", "fabric"],
    "kuca-rasveta-retro-lampe": ["lamp", "retro", "abazur"],
    "kuca-namestaj-stolice-fotelje": [
        "stolic",
        "stolick",
        "fotelj",
        "taburet",
        "hoklic",
        "klup",
        "trosed",
        "dvosed",
        "sofa",
        "kauc",
    ],
    "kuca-namestaj-stolovi-i-komode": [
        "stol",
        "komod",
        "nocn",
        "pisac",
        "radni",
        "toaletn",
    ],
    "kuca-namestaj-ormari-i-vitrine": [
        "orman",
        "vitrin",
        "regal",
        "polic",
        "kredenc",
        "sifonjer",
        "bife",
    ],
    "kuca-namestaj-retro-mid-century-komadi": [
        "retro",
        "mid$",
        "century",
        "jugoslov",
        "sezdeset",
        "sedamdeset",
    ],
    "antikviteti-namestaj": ["antik", "starinsk", "bidermajer", "stilsk"],
    "antikviteti-dekoracija": [
        "antik",
        "starinsk",
        "ogledal",
        "ram$",
        "ramov",
        "figur",
        "svecnjak",
        "tepih",
        "cilim",
    ],
    "umetnost-slike-i-crtezi": [
        "slik",
        "crtez",
        "ulje",
        "platn",
        "akvarel",
        "grafik",
        "pastel",
    ],
    "umetnost-skulpture": ["skulptur", "statu", "bista", "biste", "figur", "bronz"],
    "umetnost-fotografija": ["fotografij", "fotk"],
    "umetnost-rucni-radovi": [
        "vez$",
        "vezen",
        "goblen",
        "heklan",
        "pleten",
        "rucn",
        "cipk",
    ],
    "umetnost-printovi-i-plakati": ["print", "plakat", "poster", "reprodukc"],
    "tehnika-i-elektronika-mobilni-telefoni": [
        "telefon",
        "mobil",
        "iphone",
        "samsung",
        "nokia",
        "xiaomi",
        "huawei",
        "motorola",
    ],
    "tehnika-i-elektronika-racunari-i-oprema": [
        "racunar",
        "laptop",
        "kompjuter",
        "tastatur",
        "mis$",
        "monitor",
        "tablet",
        "ipad",
        "macbook",
        "stampac",
    ],
    "tehnika-i-elektronika-tv-i-audio": [
        "televizor",
        "tv$",
        "radio",
        "gramofon",
        "zvucnik",
        "pojacal",
        "kasetofon",
        "slusalic",
        "ploc",
        "vinil",
        "linij",
    ],
    "tehnika-i-elektronika-foto-i-video-oprema": [
        "fotoaparat",
        "aparat",
        "kamer",
        "objektiv",
        "canon",
        "nikon",
        "zenit",
        "polaroid",
        "blic",
    ],
    "tehnika-i-elektronika-kucni-aparati": [
        "frizider",
        "sporet",
        "mikser",
        "usisivac",
        "pegl",
        "fen$",
        "toster",
        "ves$",
        "masin",
        "aparat",
    ],
    "tehnika-i-elektronika-gaming": [
        "gaming",
        "konzol",
        "playstation",
        "xbox",
        "nintendo",
        "igric",
        "dzojstik",
        "sega",
        "atari",
    ],
    "kolekcionarski-predmeti-stari-novac": [
        "novac",
        "novcic",
        "kovanic",
        "dinar",
        "numizmat",
        "novcanic",
    ],
    "kolekcionarski-predmeti-znacke": [
        "znack",
        "bedz",
        "orden",
        "medalj",
        "pin$",
        "pinov",
    ],
    "kolekcionarski-predmeti-razglednice": [
        "razglednic",
        "markic",
        "marke",
        "filatel",
        "dopisnic",
    ],
    "kolekcionarski-predmeti-stare-knjige": [
        "knjig",
        "roman",
        "strip",
        "casopis",
        "enciklopedij",
        "izdanj",
    ],
    "kolekcionarski-predmeti-satovi": [
        "sat$",
        "rucni",
        "dzepni",
        "budilnik",
        "zidni",
        "omega",
        "seiko",
        "swatch",
    ],
    "sport-i-slobodno-vreme-bicikli": ["bicikl", "rog$", "pony", "bmx$"],
    "sport-i-slobodno-vreme-fitnes-oprema": [
        "fitnes",
        "teg$",
        "tegov",
        "bucic",
        "traka",
        "sobni",
        "orbitrek",
        "prostirk",
    ],
    "sport-i-slobodno-vreme-kamp-oprema": [
        "kamp",
        "sator",
        "vrec",
        "ranac",
        "rancev",
        "planinar",
        "ribolov",
    ],
    "sport-i-slobodno-vreme-instrumenti": [
        "gitar",
        "klavir",
        "harmonik",
        "violin",
        "bubanj",
        "bubnjev",
        "sintisajzer",
        "frula",
        "tambur",
        "saksofon",
    ],
    "sport-i-slobodno-vreme-hobiji": [
        "hobi",
        "makete",
        "maket",
        "puzzle",
        "slagalic",
        "drustven",
        "sah$",
        "sahovsk",
        "vozic",
        "lego",
    ],
    "upcycled": ["upcycl", "reciklir", "prepravlj", "preraden"],
    "handmade": ["handmade", "rucno", "unikat"],
}

# Name words too common to point at one category
STOPWORDS = {"oprema", "komadi", "stari", "stare", "predmeti", "slobodno", "vreme"}
MIN_NAME_STEM = 4  # shorter name stems (Kuća → kuc, Moda → mod) match too much
RECENT_LIMIT = 3

_LATIN = str.maketrans({"đ": "dj", "Đ": "dj"})


def normalize(text):
    """Lowercase without diacritics (č → c, đ → dj), as the picker's JS does."""
    text = unicodedata.normalize("NFD", text.translate(_LATIN).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def name_stems(name):
    """Stems of a category name's words: trailing vowels dropped (lampe → lamp)."""
    stems = []
    for word in re.findall(r"[a-z]+", normalize(name)):
        stem = word.rstrip("aeiou")
        if word not in STOPWORDS and len(stem) >= MIN_NAME_STEM:
            stems.append(stem)
    return stems


class CategoryTree:
    """Every category, loaded in one query, walked in menu order."""

    def __init__(self, categories=None):
        if categories is None:
            categories = ProductCategory.objects.all()
        categories = sorted(categories, key=lambda c: (c.order, c.name))
        self.by_id = {c.id: c for c in categories}
        self.children = defaultdict(list)
        for category in categories:
            parent = category.parent_id if category.parent_id in self.by_id else None
            self.children[parent].append(category)

    def path(self, category):
        """Names from the top level down to ``category``."""
        names, seen = [], set()
        while category is not None and category.id not in seen:  # cycle guard
            seen.add(category.id)
            names.append(category.name)
            category = self.by_id.get(category.parent_id)
        return names[::-1]

    def walk(self, parent=None, seen=None):
        """Categories under ``parent`` (None: all), depth first in menu order."""
        seen = set() if seen is None else seen
        for category in self.children[parent]:
            if category.id in seen:
                continue
            seen.add(category.id)
            yield category
            yield from self.walk(category.id, seen)

    def choices(self, ids, empty_label):
        """Select choices for ``ids``: grouped under their top-level category,
        each labelled with the rest of its path ("Rasveta › Lusteri")."""
        choices = [("", empty_label)] if empty_label is not None else []
        for top in self.children[None]:
            if top.id in ids:
                choices.append((top.id, top.name))
            group = [
                (c.id, " › ".join(self.path(c)[1:]))
                for c in self.walk(top.id)
                if c.id in ids
            ]
            if group:
                choices.append((top.name, group))
        return choices

    def picker(self, ids):
        """The picker's groups: each top-level category with its choosable
        categories in sections (named by the middle level, if any)."""
        groups = []
        for top in self.children[None]:
            group = {"name": top.name, "id": top.id if top.id in ids else None}
            sections = []
            direct = []
            for child in self.children[top.id]:
                if child.id in ids:
                    direct.append(self._leaf(child))
                below = [self._leaf(c) for c in self.walk(child.id) if c.id in ids]
                if below:
                    sections.append({"name": child.name, "items": below})
            if direct:
                sections.insert(0, {"name": "", "items": direct})
            group["sections"] = sections
            if group["id"] or sections:
                groups.append(group)
        return groups

    def _leaf(self, category):
        return {"id": category.id, "name": category.name}

    def stems(self, category):
        """Words that suggest ``category``: its path's name stems and keywords."""
        stems = []
        for name in self.path(category):
            stems += name_stems(name)
        stems += CATEGORY_KEYWORDS.get(category.slug, [])
        return sorted(set(stems))


def recent_category_ids(seller, ids):
    """Up to RECENT_LIMIT of ``ids`` the seller used most in their latest listings."""
    if seller is None or seller.pk is None:
        return []
    latest = (
        seller.products.filter(is_deleted=False, category_id__in=ids)
        .order_by("-created_at", "-id")
        .values_list("category_id", flat=True)[:30]
    )
    counts = Counter(latest)
    # Most used first; Counter keeps first-seen (most recent) order on ties
    return [pk for pk, _ in counts.most_common(RECENT_LIMIT)]


def picker_data(tree, ids, seller):
    """JSON for static/js/category-picker.js (rendered with json_script)."""
    ids = set(ids)
    return {
        "groups": tree.picker(ids),
        "categories": {
            str(c.id): {"path": tree.path(c), "stems": tree.stems(c)}
            for c in tree.walk()
            if c.id in ids
        },
        "recent": recent_category_ids(seller, ids),
    }
