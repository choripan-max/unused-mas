"""English names for drug lots written in other European languages.

Drug names are matched against names.txt after reducing spelling variants to a common
form (flukonazol, fluconazolum, флуконазол -> fluconazole). Nothing is guessed: if no
name matches, no translation is given. words.txt holds reviewed brand names, phrases and
typos. near() only suggests: a suggestion must be checked and added to words.txt.
"""
import re, unicodedata
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
CYRILLIC = {**dict(zip("абвгдезийклмнопрстуфцъьыэ", "abvgdeziiklmnoprstufca'ie")), **{
    "ж": "zh", "х": "h", "ч": "ch", "ш": "sh", "щ": "sht", "ю": "iu", "я": "ia", "'": ""}}
LETTERS = {"ł": "l", "ß": "ss", "ø": "o", "æ": "ae", "đ": "d", "ı": "i"}


def plain(text):
    text = text.lower().replace("хл", "kl")
    text = "".join(CYRILLIC.get(c, LETTERS.get(c, c)) for c in unicodedata.normalize("NFC", text))
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def skeleton(word, strip=True):
    w = re.sub(r"[^a-z]", "", plain(word))
    for a, b in (("ph", "f"), ("sch", "s"), ("ch", "k"), ("h", ""), ("ae", "e"), ("oe", "e"), ("y", "i"),
                 ("j", "i"), ("w", "v"), ("qu", "kv"), ("q", "k"), ("x", "ks"), ("ts", "s")):
        w = w.replace(a, b)
    w = re.sub(r"c(?=[ei])", "s", w).replace("c", "k").replace("z", "s")
    w = re.sub(r"(.)\1+", r"\1", w)
    if strip and len(w) > 5:
        w = re.sub(r"(?:iev|um|us|is|as|os|[aeiou]+)$", "", w)
    return w


# Mineral salts: (cation, anion) next to each other or written as one word.
CATIONS = [("sodium", r"(?:nat(?:r|ri|rii|rium|riu|rijev|rija|rio|rn\w*)|natri\w*|sodi\w*|sodn\w*|sodu|na)"),
           ("potassium", r"(?:kali\w*|kalij\w*|potas\w*|draseln\w*|k)"),
           ("magnesium", r"(?:magne\w*|horecnat\w*|mg)"), ("calcium", r"(?:calci\w*|kalci\w*|kaltsi\w*|vapenat\w*|wapni\w*|ca)"),
           ("zinc", r"(?:zinc\w*|zink\w*|cink\w*|cynk\w*|tsink\w*)"), ("iron", r"(?:ferr[iou]\w*|fier\w*|iron|zelez\w*|raud\w*|fer)"),
           ("barium", r"(?:bari[iu]\w*|baro)"), ("ammonium", r"(?:am+oni\w*)"), ("lithium", r"(?:lith?i\w*)"),
           ("silver", r"(?:argent\w*|argint\w*|srebr\w*)"), ("potassium", r"(?:kaalium\w*)"), ("sodium", r"(?:naatrium\w*)")]
ANIONS = [("bicarbonate", r"(?:(?:hydrogeni|hidrogeni|acido|hydrogen)[ -]?(?:carbon|karbon)\w*|bi(?:c|k)ar?bon\w*|vodikov\w* karbonat\w*|wodoroweglan\w*)"),
          ("chloride", r"(?:chlor(?:id|ur|ek|k)\w*|c?h?lor[iu]d\w*|clorur\w*|klorid\w*|kloriid\w*)"),
          ("sulfate", r"(?:sul(?:f|ph)a[ts]\w*|siran\w*|siarczan\w*|solfat\w*)"),
          ("gluconate", r"(?:gl[iy]?[iu]?[ck]onat\w*|gluconas)"), ("carbonate", r"(?:[ck]arbon(?:at|as|ic)\w*|weglan\w*)"),
          ("phosphate", r"(?:(?:ph|f)os(?:ph|f)a[ts]\w*|glicerofosfat\w*|glycerophosphat\w*)"), ("lactate", r"(?:la[ck]ta[ts]\w*)"),
          ("acetate", r"(?:a[ct]s?eta[ts]\w*)"), ("citrate", r"(?:[ct]s?itra[ts]\w*)"), ("nitrate", r"(?:a[zs]ota[ts]\w*|nitra[ts]\w*)"),
          ("oxide", r"(?:oxid\w*|oxyd\w*|tlen\w*|oksiid\w*|oksid\w*)"), ("iodide", r"(?:iodid\w*|jodid\w*|iodur\w*)"),
          ("permanganate", r"permanganat\w*"), ("fumarate", r"fumar\w*"), ("thiosulfate", r"(?:th?ios[uo]l(?:f|ph)a[ts]\w*|tiosiran\w*)"),
          ("nitrite", r"nitrit\w*"), ("bromide", r"brom(?:id|ur)\w*"), ("aspartate", r"asparta[ts]\w*")]

# Dosage forms, most specific first. Only the first of each group is used.
FORMS = [(re.compile(p), e) for p, e in [
    (r"compr?\w*\.? ?film|film\w*tab|powlekan|potahovan|filmsuzuk|filmovertru|apvalkot|polumeeri|film[- ]?coated|recub", "film-coated tablets"),
    (r"(?:tab|comp|cpr)\w*\.? ?(?:efferv|eferv)|musuja|kihisev|sumiv|brusetab|brausetab", "effervescent tablets"),
    (r"orodisp|smelte|schmelztab|suus dispergeeruv", "orodispersible tablets"),
    (r"tyggetab|kautab|narimistab|masticab|zucia|chewable", "chewable tablets"),
    (r"(?:tab|comp|cpr)\w*\.?.{0,25}(?:elib\w* ?prel|retard|prolong)|depottab|retardtab|toimeainet prolongeeritult", "modified-release tablets"),
    (r"gastroresist|gastrorez|dojelit|enterotab|magensaft", "gastro-resistant tablets/capsules"),
    (r"retardkaps|depotkaps|caps\w*\.? ?(?:elib|ret)", "modified-release capsules"),
    (r"\bta(?:b|bl|bs)\b|tabl[ei]t|\bcompr(?!es)|\bcpr\b|\btb\b|tablett|tabletek|\bcp\b|\bcomp\b", "tablets"),
    (r"\bcaps(?!aic|ular)|kaps[ue]l(?!kar)|kapsler|\bcps\b", "capsules"),
    (r"(?:sol|pic|susp|unguent|gel|ung)\w*\.? ?(?:oft|oph|oculis)|ojendrab|augentropf|silmatilg|eye drop|kapki za ochi|krople do oczu|ocnye|collir|oftalmic|\boft\b|do oczu", "eye preparation"),
    (r"ojensalve|augensalb|silmasalv", "eye ointment"),
    (r"ore(?:drab)|ohrentropf|korvatilg|\botic|auricul", "ear drops"),
    (r"spray\w* naz|nas(?:al|en)\s?spr|naesespray|nasenspray|ninasprei|spray nazal", "nasal spray"),
    (r"(?:pulb|pulv|powder|prasek|proszek|pulber|prah)\w*.{0,30}(?:inj|inf|perf|sust|wstrz|konc)|subst\w* uscat|liof", "powder for injection/infusion"),
    (r"(?:conc|konc|kontsentr)\w*.{0,35}(?:perf|inf)", "concentrate for infusion"),
    (r"\bperf|infuzn|infusion|infuzi|infuus|infuseks|infuzyjn|\binf\b", "infusion"),
    (r"forfyldt|pre-?filled|sering\w* preump|precargad|ampulkostrz", "pre-filled syringe"),
    (r"\binj|injek|iniet|inyect|susteliahus|sustelahus|\bamp\b|\bamps\b|\bampu[lł]|\bfiol|wstrzyk|\biniec|inzhekt|\bsuste", "injection"),
    (r"inhal|\binh\b|nebul|pufferne|aerosol|wziewn", "for inhalation"),
    (r"vagin\w*.{0,15}(?:supo|czop|ovul|comp|cpr|tab|caps)|(?:supo|ovul|comp|cpr|tab|caps)\w*\.? ?(?:moi )?vag", "vaginal tablets/pessaries"),
    (r"suppos|supoz|\bsup\b|stikpil|czopk|cipk|supp\b|suposiit|zapfch|\bkup\b", "suppositories"),
    (r"\bcrem|\bkrem|creme|\bkreem", "cream"), (r"unguent|\bung\b|\bsalbe|\bsalve|\bsalv\b|\bmasc|\bmast\b|unguento|pomad|\bsalf|\bmaz\b", "ointment"),
    (r"\bgel\b|geel\b|\bzel\b|\bgeel", "gel"), (r"plaster|plasture|\bpatch|transderm|depotplast|pflaster", "transdermal patch"),
    (r"\bsir(?:op|up|\b)|syrop|syrup|siirup", "syrup"),
    (r"orale? drab|tropfen|pic\w*\.? ?or|kropl|tilgad|kapki|\bpicaturi", "drops"),
    (r"(?:sol|susp)\w*\.? ?or|oral opl|oral susp|suukaud|doustn|peroral|\bpor\.? (?:sol|gtt|sus|tbl|plv)", "oral liquid"),
    (r"\bgranul(?!o[ck])|\bplic|saszet|sachet|sacket|oregranul", "granules/sachets"),
    (r"\blotiun|\blotio|\blocao", "lotion"), (r"sampo|shampo|szampon", "shampoo"), (r"\bspray|sprei|\baeroz", "spray"),
    (r"\bovul|vaginal|vagitor", "vaginal preparation"),
    (r"\bpulb|\bpulv|\bpowder|proszek|\bpulber|\bpulver", "powder"), (r"\bsol\b|solut|\broztok|roztw|lahus|oplosn|raztvor|tirpal|soluz|oldat|\bsolucion", "solution"),
]]
GERMAN_FORMS = {"TAB": "tablets", "FTA": "film-coated tablets", "RET": "modified-release tablets", "REK": "modified-release capsules",
                "KAP": "capsules", "HKP": "hard capsules", "CRE": "cream", "SAL": "ointment", "GEL": "gel", "SIR": "syrup",
                "LOE": "solution", "LOT": "lotion", "ATR": "eye drops", "AUS": "eye ointment", "SUP": "suppositories",
                "PFT": "transdermal patches", "TEI": "oral drops", "SUE": "oral suspension", "BTA": "effervescent tablets",
                "SMT": "orodispersible tablets", "KTA": "chewable tablets", "TMR": "gastro-resistant tablets",
                "KMR": "gastro-resistant capsules", "ILO": "solution for injection", "PLE": "powder for oral solution"}

# Product groups, used when no drug name is found.
GROUPS = [(re.compile(p), e) for p, e in [
    (r"i[nm]?m+uno ?gl[oa]bul|inmunoglob|inmunoglub|imunoglob|immunoglob", "immunoglobulins"), (r"vac+in|szczepi|vaktsi|ockovac|vakcin|cepiv", "vaccines"),
    (r"kontrast|contrast", "contrast media"), (r"przeciwnowotw|cytostat|citostat|onkolog|oncolog|chemioter|chemoter|protinador|himioter", "cancer medicines"),
    (r"zywieni\w* poza|parenter\w* (?:zyw|nut|nutr)|(?:nutrit|nutriz|vyziv)\w* parenter|parenteraln\w* vyziv", "parenteral nutrition"),
    (r"zywien\w* doj|enteral|zywieniow|nutrit|nutriz|\bdiet[ay]?\b|mlek\w*zast|hrana|lapte", "clinical nutrition"),
    (r"amino ?a[ck]i|aminoaci|aminohap|aminokwas|aminokysel", "amino acids"), (r"lipid|lipii", "lipid emulsion"),
    (r"ele[ck]trol", "electrolytes"), (r"dezynf|dezinf|desinf|disinf|antisept|antysept", "disinfectants/antiseptics"),
    (r"opatrunk|obvaz|pansament|przeviaz|prevrazoch|medicazion", "dressings"), (r"hemofiltr|dializ|dialys", "dialysis products"),
    (r"antybiotyk|antibiot", "antibiotics"), (r"insulin", "insulins"), (r"hormon", "hormones"), (r"psychotrop|psihotrop", "psychotropic medicines"),
    (r"narkot|opioid|odurzaj", "narcotics"), (r"anestez|anestet|anaesth|znieczul", "anaesthetics"),
    (r"czynnik\w* krzepn|faktor|factor", "clotting factor"), (r"antisier|antiser|serum\b|surowic|protiserum|\bserumi", "antisera"),
    (r"antitoxin|antitoks|antiviper", "antitoxin"), (r"alergol|alerge?n|priktest", "allergy tests/allergens"),
    (r"ringer|sterofundin|izotonic|crystalloid|cristaloid", "crystalloid infusion solution"),
    (r"programow? lek|program\w* lekow", "medicines for state drug programmes"), (r"recept(?:ur|ow)", "ingredients for pharmacy compounding"),
    (r"plyn\w* infuz|infuzyjn|infuzn|infuzion|infusion|perfuz|infuus|infuzin", "infusion solutions"),
    (r"okulist|oftalm|ophthal|do oczu|zmyslov", "eye medicines"), (r"srdcov|kardiol|cardiol|sercow", "heart medicines"),
    (r"respirac|dychac|oddechow", "respiratory medicines"), (r"nervov|neurol|nerwow", "nervous system medicines"),
    (r"dermatol|skory|skor[ay]\b", "skin medicines"), (r"suplement|integrator|doplnk|hrani\w* dobav", "food supplements"),
    (r"kosmet", "cosmetics"), (r"vitamin|vitamina|witamin", "vitamins"), (r"spozywcz", "special foods"),
    (r"\bpump[ay]\b|wyrob\w* medyczn|zdravotnick\w* prostr|dispozitiv|dispositiv|meditsinski izdel|medicinsk\w* izdel", "medical devices"),
    (r"\bcarbune|carbogranul|carbomix|wegiel (?:akt|lecz)", "activated charcoal"), (r"plasma|osocz", "plasma products"), (r"smoczk", "feeding teats"),
    (r"strzykaw|fecskend|jering|syring|siring", "syringes"), (r"injekcios tu|\bigl[yi]\b", "needles"), (r"import\w* docel", "individually imported medicines"),
    (r"tests?\b|testy", "tests"), (r"probiot|prebiot|lactobac|bifidobact|mikrobiot", "probiotics"),
    (r"tracheosto", "tracheostomy tubes"), (r"\bcv[cp]\b|picc|midline", "venous catheters"),
    (r"hemostat|tampon", "haemostatic products"), (r"plukan|irig|irrig|przeplukiw|irygac", "irrigation solutions"),
    (r"\bran\b|\bplag|wound", "wound care"), (r"kompres|\bgaz[ae]\b|plaster|gabk", "dressings"),
    (r"clism", "enema"), (r"mleko|mleka|biberon|flasiek|omogeneizz", "baby food and feeding"), (r"zywnos|potravin|nutric", "clinical nutrition"),
    (r"antywirus|antivir", "antivirals"), (r"antyinfekt|antiinfekt", "anti-infectives"), (r"kortykoster|kortikoster|corticoster", "corticosteroids"),
    (r"immunosup|imunosup", "immunosuppressants"), (r"analget|bolkouspok|przeciwbol", "painkillers"), (r"diabet", "diabetes medicines"),
    (r"urolog", "urology medicines"), (r"antifibrinol", "antifibrinolytics"), (r"antineoplast", "cancer medicines"), (r"krvospir|kravospir", "haemostatic products"),
    (r"upoiavas|upoiavast", "narcotics"), (r"kalcie\w* inhibit", "calcium channel blockers"), (r"przeciwzapal|przeciwreumat", "anti-inflammatory medicines"),
    (r"odkazaj|do mycia|czyszcz|detergent|limpieza|dekontamin|myjk|mycia|curatare", "cleaning and disinfection products"),
    (r"but[ei]lk|torebk|sloik|opakowan\w* aptecz|podkladk|etichete|oplatk|kapsul\w* skrob|amylacea|unguator|kapsulkark|capsule de hart", "pharmacy packaging and equipment"),
    (r"worek|worki|vaky\b", "infusion/nutrition bags"), (r"cieniujac", "contrast media"), (r"barwnik", "diagnostic dyes"),
    (r"salmonel|shigel|yersin|\banti [oh]\b|\bh:|\bo:|poly a-e|h multifase|aglutinar", "diagnostic antisera"),
    (r"zel\w* nawilz|lubryk|optilube|jelly", "sterile lubricant gel"), (r"latwopal", "flammable liquids"), (r"autoinjekt", "auto-injectors"),
    (r"oftam|\boft\b|\bocul", "eye medicines"), (r"tablet|syrop|\bsirop|ampul|kapsulk|\bcompr|\bcpr\b|\bcaps", "medicines"),
    (r"plyn[yu]?\b|razt?vor|\bsol\b|\bsolut|tirpal|roztwor", "solutions"), (r"crem[ae]\b|\bung\w*|\bgel\b|lotiu", "skin products"),
    (r"com?m?binat|cimbinat|\bcomb\b", "combination product"),
    (r"\blek(?:i|ow|u|y|ovi)?\b|lekov|leciv|lieciv|lieky|lijek|lekarstv|medi[ck]ament|farma[ck]|produkt\w* leczn|zdravil|\bvaist|gyogyszer|ravim(?!\s*\d)|medicin", "medicines"),
]]
LOT = re.compile(r"(?:pakiet|czesc|zadani[ae]|lote?s?|lotto|lotul|grupa|grupu|nabave|cast|sklop|dalis|poziciia|poz|pozycja|udbudsnummer"
                 r"|ravim|resz|osa|partie|podpakiet|nr|no)[\W_]*(?:nr|no|c|n|č)?[\W_]*(\d+[a-z]?)\b|^\W*(\d+[a-z]?)(?:[.\s]|$)")
# Titles that only point to an attachment or say that nothing is named.
ADMIN = re.compile(r"opis|zalaczn|zgodnie|pozycj|formularz|asortyment|taotlus|\bsum\b|blago iz|troskovnik|nabave|predmeta|desiert"
                   r"|ofertas|obosobena poziciia|\bfachlos|\brozne|razni|\binne|conform anexa|\bswz\b")
SALTS = re.compile(r"^(?:natri|kali|kalsi|klorid|kloriid|idroklorid|sulfat|maleat|mesilat|besilat|fosfat|asetat|tartrat|sitrat|fumarat"
                   r"|suksinat|monoidrat|desilat|ksinafoat|dimesilat|glukonat|didrat|diidrat|medoksomil|proksetil|dipropionat|valerat|furoat|bromid|disoproksil|pivoksil|aksetil|umilsi)")
ACIDS = set("acetylsalicylic ascorbic folic folinic hyaluronic benzoic valproic clavulanic cromoglicic deoxycholic etidronic fusidic gadoteric "
            "gadoxetic ibandronic mefenamic nalidixic obeticholic pamidronic carglumic salicylic thioctic tranexamic ursodeoxycholic "
            "zoledronic lactic boric citric tannic bempedoic pipemidic gadobenic gadopentetic medronic aminolevulinic aminocaproic "
            "clodronic alendronic tiludronic nicotinic".split())
PEN = {"vitamin", "alcohol"}


def load_names():
    exact, prefix = {}, []
    for line in (HERE / "names.txt").read_text(encoding="utf8").splitlines():
        for entry in [] if line.startswith("#") else line.split():
            name, _, aliases = entry.partition("=")
            shown = f"{name} acid" if name in ACIDS else name
            exact.setdefault(skeleton(name), shown)
            for alias in filter(None, aliases.split(",")):
                if alias.endswith("*"):
                    prefix.append((skeleton(alias, strip=False), shown))
                else:
                    exact.setdefault(skeleton(alias), shown)
    return exact, prefix


EXACT, PREFIX = load_names()
WORDS = dict(re.split(r"\s*=\s*", line.strip(), maxsplit=1) for line in
             (HERE / "words.txt").read_text(encoding="utf8").splitlines() if "=" in line and line[0] != "#")
PHRASES = {k: v for k, v in WORDS.items() if not k.isalpha()}
PHRASE = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in sorted(PHRASES, key=len, reverse=True)) + ")")
BY_LENGTH = {}
for _key in EXACT:
    BY_LENGTH.setdefault(len(_key), []).append(_key)


def one_edit(a, b):
    if len(a) > len(b):
        a, b = b, a
    i = next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    return a[i + 1:] == b[i + 1:] if len(a) == len(b) else a[i:] == b[i + 1:]


@lru_cache(None)
def drug(word):
    """The English name, or None."""
    if plain(word) in WORDS:
        return WORDS[plain(word)]
    key = skeleton(word)
    if len(key) < 4 and key not in ("sink", "talk", "urea", "ure"):
        return None
    if key in EXACT:
        return EXACT[key]
    for start, name in PREFIX:
        if key.startswith(start):
            return name
    for n in range(len(key) - 4, 5, -1):  # levothyroxinnatrium = levothyroxin + natrium
        for cut in (key[:n], skeleton(key[:n])):
            if cut in EXACT and SALTS.match(key[n:]):
                return EXACT[cut]
    return None


@lru_cache(None)
def near(word):
    """A drug one letter away, for a person to check. Similar names can be different drugs."""
    key = skeleton(word)
    if len(key) >= 7 and plain(word) not in WORDS and not drug(word):
        names = {EXACT[k] for n in (len(key) - 1, len(key), len(key) + 1) for k in BY_LENGTH.get(n, ())
                if k[:2] == key[:2] and one_edit(key, k)}
        if len(names) == 1:
            return names.pop()
    return None


def minerals(text):
    found = []
    for cation, c in CATIONS:
        for anion, a in ANIONS:
            m = re.search(rf"\b{c}[ .]{{0,2}}{a}|\b{a} (?:de |di )?{c}\b", text)
            if m and not any(s <= m.start() < e or m.start() <= s < m.end() for s, e, _ in found):
                found.append((m.start(), m.end(), f"{cation} {anion}"))
    return found


def translate(title, country=""):
    """(English name, "drug"/"group"/"lot") or ("", "")."""
    return detail(title, country)[:2]


@lru_cache(None)
def detail(title, country=""):
    """translate() plus (ingredients, form). Ingredients are sorted, so that lots for the
    same drug can be counted together; empty unless every ingredient is known."""
    text = plain(title)
    names = [(m.start(), m.end(), PHRASES[m[0]]) for m in PHRASE.finditer(text)]
    names += [m for m in minerals(text) if not any(s < m[1] and m[0] < e for s, e, _ in names)]
    for m in re.finditer(r"[^\W\d_]{4,}", title):
        hit = drug(m[0])
        if not hit and country == "EST":  # Estonian writes y as ü and oe as ö
            hit = drug(re.sub("[üÜ]", "y", re.sub("[öÖ]", "oe", m[0])))
        if hit and not any(s <= m.start() < e for s, e, _ in names):
            names.append((m.start(), m.end(), hit))
    if names:
        parts = list(dict.fromkeys(n for _, _, n in sorted(names)))
        if "vitamin" in parts and len(parts) > 1:
            parts.remove("vitamin")
        english = " + ".join(parts[:5]) + (" and others" if len(parts) > 5 else "")
        more = ""
        asked = sum(bool(re.search(r"[^\W\d_]{5,}", p)) and not re.search(r"(?i)solv|vial|syring|flac|s[aă]ruri|ampul", p) for p in re.split(r"[+&]|\bund\b", title))
        if len(parts) < 5 and asked > sum(1 + n.count(" + ") for n in parts):
            more = " (other ingredients: see original)"
        if country == "DEU":
            codes = re.findall(r"\b[A-Z]{3}\b", title)
            forms = list(dict.fromkeys(GERMAN_FORMS[c] for c in codes if c in GERMAN_FORMS))
        else:
            forms = []
        if not forms:
            forms = [e for p, e in FORMS if p.search(text)][:1]
        key = "" if more or len(parts) > 5 or "vitamin" in parts else " + ".join(sorted(parts))
        form = ", ".join(forms[:3])
        return (english[0].upper() + english[1:] + (f", {form}" if form else "") + more, "drug",
                key[:1].upper() + key[1:], form)
    groups = [e for p, e in GROUPS if p.search(text)][:2]
    if len(groups) > 1 and "medicines" in groups:
        groups.remove("medicines")
    lot = LOT.search(text)
    number = f" (lot {lot[1] or lot[2]})" if lot else ""
    if groups:
        english = " / ".join(groups)
        return english[0].upper() + english[1:] + number, "group", "", ""
    if lot and (ADMIN.search(text) or not re.search(r"[^\W\d_]{4,}", LOT.sub(" ", text))):
        return f"Lot {lot[1] or lot[2]}, contents not named", "lot", "", ""
    return "", "", "", ""
