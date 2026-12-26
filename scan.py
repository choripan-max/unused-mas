"""Unused marketing authorisations (MAs) in EU medicine registers.
python3 scan.py [prev]   writes site/data/<CODE>.json, tenders.json and index.json. prev = folder with last country files.
A country that fails or shrinks sharply keeps its previous file and prints FAILED. Needs openpyxl and translate.py, names.txt, words.txt."""
import collections, hashlib, concurrent.futures as cf, csv, datetime, gzip, html, http.cookiejar, io, json, math, re, sys, time
import urllib.parse, urllib.request, warnings, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import openpyxl
import translate as T
warnings.simplefilter("ignore")
HERE = Path(__file__).parent
OUT = HERE / "site" / "data"
PREV = Path(sys.argv[1]) if len(sys.argv) > 1 else None
TODAY = datetime.date.today().isoformat()
NAMES = {"FRA": "France", "ESP": "Spain", "PRT": "Portugal", "ITA": "Italy", "CZE": "Czechia", "HRV": "Croatia", "LVA": "Latvia"}


def get(url, data=None, headers={}, opener=None, tries=3):
    for n in range(tries):
        try:
            q = urllib.request.Request(url, data, {"User-Agent": "ma-register-scan/1.0", **headers})
            return (opener or urllib.request.build_opener()).open(q, timeout=90).read()
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(2 * n + 1)


def iso(text):  # dd/mm/yyyy, dd.mm.yyyy
    m = re.match(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text or "")
    return f"{m[3]}-{int(m[2]):02}-{int(m[1]):02}" if m else ""


def xlsx(blob):
    # read_only mode trusts a wrong size stated in the Portuguese file, so load it fully
    return [r for r in openpyxl.load_workbook(io.BytesIO(blob)).active.iter_rows(values_only=True)]


# Each country returns (unused, total): unused = list of dicts, total = [(company, id)] of all MAs in the register
# without central EU authorisations, homeopathics and parallel imports.
def ma(id, name, substance, form, holder, status, date="", since="", proc="", url="", strength=""):
    return dict(id=id, name=name.strip(), substance=substance.strip(), form=form.strip(), holder=re.sub(r"\s+", " ", holder).strip(),
                status=status, date=date, since=since, proc=proc, url=url, strength=(strength or "").strip())


CENTRAL = set()  # brands authorised centrally by the EU, to drop them from Portugal, which does not state the procedure


def france():
    B = "https://base-donnees-publique.medicaments.gouv.fr/"
    def table(f):
        raw = get(B + "download/file/" + f)
        try: t = raw.decode("utf-8")
        except UnicodeDecodeError: t = raw.decode("cp1252", "replace")
        return [l.split("\t") for l in t.splitlines() if l.strip()]
    sub = collections.defaultdict(dict)
    for r in table("CIS_COMPO_bdpm.txt"):
        if len(r) > 6 and r[6] == "SA": sub[r[0]][r[3].strip()] = 1
    P = {"Procédure nationale": "National", "Procédure décentralisée": "Decentralised", "Procédure de reconnaissance mutuelle": "Mutual recognition"}
    out, total = [], []
    for r in table("CIS_bdpm.txt"):
        if r[4] != "Autorisation active" or r[5] not in P: continue
        total.append((r[10].strip(), r[0]))
        if r[6].startswith("Non"):
            out.append(ma(r[0], r[1], " + ".join(sub[r[0]]), r[2], r[10], "Not marketed", iso(r[7]), proc=P[r[5]], url=B + f"medicament/{r[0]}/extrait"))
    return out, total


def spain():
    def page(c, n): return json.loads(get(f"https://cima.aemps.es/cima/rest/medicamentos?comerc={c}&autorizados=1&pagina={n}"))
    out, total = [], []
    with cf.ThreadPoolExecutor(5) as ex:
        for c in (0, 1):
            first = page(c, 1); pages = math.ceil(first["totalFilas"] / first["tamanioPagina"])
            rows = first["resultados"] + [r for p in ex.map(lambda n: page(c, n), range(2, pages + 1)) for r in p["resultados"]]
            if len(rows) < first["totalFilas"] * .98: raise ValueError("incomplete")
            for r in rows:
                if r.get("ema"): CENTRAL.add(base(r["nombre"]).lower())
                if r.get("ema") or not re.fullmatch(r"\d{4,6}", r["nregistro"]): continue
                total.append((r["labtitular"], r["nregistro"]))
                if c == 0:
                    d = r.get("estado", {}).get("aut")
                    out.append(ma(r["nregistro"], r["nombre"], (r.get("vtm") or {}).get("nombre", ""), (r.get("formaFarmaceutica") or {}).get("nombre", ""),
                                  r["labtitular"], "Not marketed", datetime.datetime.fromtimestamp(d / 1000, datetime.UTC).date().isoformat() if d else "",
                                  url="https://cima.aemps.es/cima/publico/detalle.html?nregistro=" + r["nregistro"], strength=r.get("dosis", "")))
    return out, total


def portugal():
    root = "https://extranet.infarmed.pt"; page = root + "/INFOMED-fo/pesquisa-avancada.xhtml"
    def export(state):
        o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        t = get(page, opener=o).decode(); seg = t[t.find('<form id="mainForm"'):]
        act = root + re.search(r'action="([^"]+)"', seg)[1]; f = {}
        for m in re.finditer(r"<input[^>]*>", seg):
            n, v = re.search(r' name="([^"]+)"', m[0]), re.search(r' value="([^"]*)"', m[0])
            if n and "checkbox" not in m[0] and n[1].startswith(("mainForm", "javax")): f[n[1]] = html.unescape(v[1]) if v else ""
        for m in re.finditer(r'<select[^>]* name="([^"]+)"', seg): f[m[1]] = ""
        f["mainForm:estado-aim_input"] = "REF_EST_AIM:001"; f["mainForm:estado-comercializacao_input"] = state
        b = "mainForm:btnDoSearch"
        r = get(act, urllib.parse.urlencode({**f, "javax.faces.partial.ajax": "true", "javax.faces.source": b, b: b,
            "javax.faces.partial.execute": "mainForm:pnlCriterios " + b, "javax.faces.partial.render": "mainForm:dt-medicamentos"}).encode(),
            {"Faces-Request": "partial/ajax", "X-Requested-With": "XMLHttpRequest"}, o).decode()
        want = int(re.search(r"rowCount:(\d+)", r)[1]); m = re.search(r"ViewState[^>]*><!\[CDATA\[([^\]]+)", r)
        if m: f["javax.faces.ViewState"] = m[1]
        k = "mainForm:dt-medicamentos:btnExpExcel"
        rows = xlsx(get(act, urllib.parse.urlencode({**f, k: k}).encode(), opener=o))[1:]
        if len(rows) < want * .98: raise ValueError("incomplete")
        return rows
    out, total = [], []
    for state in ("REF_EST_COMERC:002", "REF_EST_COMERC:001"):
        for s, n, form, dose, holder, gen, aim, com in (tuple(map(lambda c: str(c or ""), r[:8])) for r in export(state)):
            i = "|".join((n, form, dose, holder)); total.append((holder, i))
            if state.endswith("2") and com.startswith("N"):
                out.append(ma(i, n, s, form, holder, "Not marketed", url=page, strength=dose))
    return out, total


def italy():
    rows = csv.DictReader(io.StringIO(get("https://drive.aifa.gov.it/farmaci/confezioni_fornitura.csv").decode("utf-8-sig", "replace")), delimiter=";")
    P = {"Procedura Nazionale": "National", "Procedura Mutuo riconoscimento o Decentrata": "Mutual recognition or decentralised"}
    packs = {r["CODICE_AIC"]: r for r in rows if r["TIPO_PROCEDURA"] in P and r["STATO_AMMINISTRATIVO"] == "Autorizzata"}
    total = [(r["RAGIONE_SOCIALE"], r["COD_FARMACO"]) for r in packs.values()]
    t = get("https://www.aifa.gov.it/documents/20142/847339/elenco_medicinali_carenti.csv").decode("cp1252", "replace")
    rows = list(csv.reader(io.StringIO(t), delimiter=";")); top = next(i for i, r in enumerate(rows) if r and r[0] == "Nome medicinale")
    out = []
    for r in rows[top + 1:]:
        if len(r) < 9 or "cessata commercializzazione definitiva" not in r[8].lower(): continue
        p = packs.get(r[1].strip().zfill(9))
        if p: out.append(ma(p["CODICE_AIC"], p["DENOMINAZIONE"], p["PA_ASSOCIATI"].replace("/", " + "), p["FORMA"], p["RAGIONE_SOCIALE"], "Pack permanently discontinued",
                            since=iso(r[5]), proc=P[p["TIPO_PROCEDURA"]], url="https://medicinali.aifa.gov.it/", strength=p["DESCRIZIONE"]))
    return out, total


def czechia():
    B = "https://opendata.sukl.gov.cz/soubory/NKOD/DLP/nkod_dlp_"
    tab = lambda n: list(csv.DictReader(io.StringIO(get(B + n + ".csv").decode("utf-8-sig"))))
    org = {(r["ZKR_ORG"], r["ZEM"]): r["NAZEV"] for r in tab("organizace")}
    form = {r["FORMA"]: r["NAZEV_EN"] or r["NAZEV"] for r in tab("formy")}
    sub = {r["KOD_LATKY"]: r["NAZEV_EN"] or r["NAZEV_INN"] for r in tab("lecivelatky")}
    P = {"NAR": "National", "RMS": "Mutual recognition or decentralised (lead country)", "CMS": "Mutual recognition or decentralised"}
    g = collections.defaultdict(list)
    for r in tab("lecivepripravky"):
        if r["REG_PROC"] == "EUR": CENTRAL.add(base(r["NAZEV"]).lower())
        if r["REG"] == "R" and r["REG_PROC"] in P and not r["SDOV"] and r["TYP_LP"] != "HO": g[r["RC"]].append(r)
    out, total = [], []
    for rc, packs in g.items():
        r = packs[0]; h = org.get((r["DRZ"], r["ZEMDRZ"]), r["DRZ"]); total.append((h, rc))
        if all(p["DODAVKY"] == "0" for p in packs):
            out.append(ma(rc, r["NAZEV"], " + ".join(sub.get(c.strip(), "") for c in r["LL"].split(",")), form.get(r["FORMA"], r["FORMA"]), h,
                          "No deliveries in the last 6 months", proc=P[r["REG_PROC"]], url="https://prehledy.sukl.cz/prehled_leciv.html#/leciva/" + r["KOD_SUKL"], strength=r["SILA"]))
    return out, total


def croatia():
    page = "https://www.halmed.hr/en/lijekovi/Baza-lijekova"; out, total = [], []
    for code, status in ((85, ""), (88, ""), (86, "Supply permanently stopped or not marketed"), (87, "Never marketed")):
        t = get(page, f"status_lijeka={code}&trazi_baza=OK".encode()).decode("utf-8", "replace")
        rows = xlsx(get("https://www.halmed.hr" + re.search(r"/en/Download/xls/lijekovi/[^\"]+", t)[0]))
        top = next(i for i, r in enumerate(rows) if r[0] == "Name")
        for r in rows[top + 1:]:
            if not r[0] or not str(r[2] or "").startswith("HR-H"): continue  # central EU authorisations have no HR number
            total.append((r[8] or "", r[2]))
            if status:
                w = [x.strip() for x in (r[8] or "").split(",")]
                holder = ", ".join(w[:2] if len(w) > 2 and T.plain(w[1]).replace(".", "") in LEGAL else w[:1]) + (f", {w[-1]}" if len(w) > 2 else "")
                out.append(ma(r[2], r[0], (r[3] or "").replace(";", " + "), r[5] or "", holder, status, iso(r[9]), url=page))
    return out, total


def latvia():
    B = "https://dati.zva.gov.lv/zalu-registrs/"
    st = {r["product_id"]: r for r in csv.DictReader(io.StringIO(get(B + "export/zr-prd-status.csv").decode("utf-8-sig")))}
    z = zipfile.ZipFile(io.BytesIO(get(B + "export/HumanProducts.xml.zip")))
    P = {"Decentralizētā": "Decentralised", "Savstarpējās": "Mutual recognition", "Nacionālā": "National"}
    g = collections.defaultdict(list)
    for p in ET.parse(z.open(z.namelist()[0])).getroot().find("products"):
        d = {c.tag: (c.text or "").strip() for c in p}
        if "centraliz" in d["authorisation_procedure"] and d["authorisation_procedure"].startswith("Eiropas"): CENTRAL.add(base(d["short_name"]).lower())
        if d["status"] == "1" and d["prd_removed"] == "0" and not d["parallel_importer"] and d["authorisation_procedure"].split()[0] in P: g[d["authorisation_no"]].append(d)
    out, total = [], []
    for no, packs in g.items():
        d = packs[0]; s = [st.get(p["product_id"]) for p in packs]; total.append((d["marketing_authorisation_holder"], no))
        if None in s or any(x["mah_status"] == "1" or x["stock_status"] == "1" or x["stock_status_pharm"] == "1" for x in s): continue
        stop = max((x["mah_withdraw_date"] for x in s if x["mah_status"] == "0"), default="")
        try: date = datetime.datetime.strptime(d["date_of_authorisation"], "%d-%b-%y").date().isoformat()
        except ValueError: date = ""
        out.append(ma(no, d["short_name"] or d["original_name"], d["active_substance"].replace(",", " + "), d["pharmaceutical_form"], d["marketing_authorisation_holder"],
                      "Company reports it unavailable, no stock" if any(x["mah_status"] == "0" for x in s) else "Never reported as marketed, no stock",
                      date, stop if stop <= TODAY else "", P[d["authorisation_procedure"].split()[0]], B + "info/" + no, d["strength"]))
    return out, total


# ---- forms, in the order they are tested
FORMS = [("Eye, ear and nose", r"o[fp]h?t[ah]l|collyre|colirio|collirio|\beye|\bear\b|auric|\botic|\botol|nas[ae]l|nasale|\bnos|za oko|za oci|za uho|occhi|oeil|ocular|\bkapi za (?:oc|us|no)|ophtalm"),
 ("Inhalation", r"inhal|inalaz|nebuli|aerosol|inhalat"), ("Injection and infusion", r"inj|inie[tz]|inye|perfu[sz]|infu[sz]|parenter|implant|intraven|dialy|dialis"),
 ("Vaginal and rectal", r"vagin|supo[sz]|suppos|ovul|rectal|pessar|cepic|enema|rettal|uterin|intra-?uterin|rektaln"),
 ("Patches", r"transderm|patch|emplast|parche|cerott|adesivo|sistema trans|flaster|plaster"),
 ("Capsules", r"g[ei]lul|capsul|kapsul"), ("Tablets", r"compr|tablet|pastil|lozenge|drag[ei]e|pastigl"),
 ("Creams, gels and ointments", r"crem|\bgel|pomm?ad|pasta|unguent|ointment|\bmast|krema|lotion|locion|loca?o|lozion|shamp|champ|sampon|cutan|topic|skin|emulsion for|foam|espuma|schium|mousse|nail|vernis|unhas|medicated"),
 ("Oral liquids and drops", r"sirop|jarabe|xarope|syrup|sciropp|sirup|gout|gota|drops|gocce|kapi|oral|buv|solu[cz]|suspen|otopin|solution|liquid"),
 ("Powders and granules", r"granul|poudre|polvo|polver|\bpo\b|powder|prasak|sachet|tisan|\btea\b|\bcaj")]
FORMS = [(n, re.compile(p)) for n, p in FORMS]
def category(*texts):
    for t in texts:
        t = T.plain(t)
        for n, p in FORMS:
            if p.search(t):
                if n == "Oral liquids and drops" and re.search(r"granul|poudre|polvo|\bpo\b|powder|prasak|polver", t): return "Powders and granules"
                return n
    return "Other"

# ---- companies
LEGAL = set("""sa s a sas sarl srl spa sl slu sau ag gmbh kg co kgaa ltd limited plc bv b v nv n ab oy as aps zrt nyrt kft doo dd d o ood ad eood sp z oo zoo inc llc lda ltda unipessoal
 sasu eurl se r l p sro s.r.o hf ehf mbh und the and et e de des du la le les y i cie company corporation corp scs sca ks k ou sia uab c u in di del societa per azioni unip t with member sole dac eeig""".split())
SKIP = set("""laboratoire laboratoires laboratorio laboratorios laboratori labs lab laboratories laboratory farma pharma pharmaceutical pharmaceuticals pharmaceutica farmaceutica farmaceutici farmaceutico
 industria industrias industrie industria pharmazeutische pharmazeutischer pharmazeutika arzneimittel sociedade societe sociedad produtos productos especialidades farmaceuticas farmaceuticos group grupo gruppo holding international europe european
 healthcare health medical medicines medicine dr instituto istituto institut compania companhia nova fabrica fabbrica chemical chemicals chemisch chemische zaklady zaklad farmaceutyczne sanitas central""".split())
ALIAS = {"eurogenerics": "stada", "eg": "stada", "ciclum": "stada", "stadapharm": "stada", "walmark": "stada", "hemofarm": "stada", "thornton": "stada", "ratiopharm": "teva", "actavis": "teva", "mepha": "teva", "pliva": "teva",
 "mylan": "viatris", "meda": "viatris", "rottapharm": "viatris", "biogaran": "servier", "egis": "servier", "hexal": "sandoz", "lek": "sandoz", "ebewe": "sandoz", "winthrop": "sanofi", "genzyme": "sanofi", "janssen": "johnson", "wyeth": "pfizer", "hospira": "pfizer",
 "glaxosmithkline": "gsk", "glaxo": "gsk", "smithkline": "gsk", "viiv": "gsk", "merck sharp": "msd", "organon": "organon", "lilly": "lilly", "eli": "lilly", "schering": "bayer", "allergan": "abbvie", "abbott": "abbott", "krka": "krka", "gedeon": "gedeon richter", "richter": "gedeon richter",
 "arrow": "aurobindo", "generis": "aurobindo", "zentiva": "zentiva", "helvepharm": "zentiva", "alvogen": "zentiva", "boehringer": "boehringer ingelheim", "bristol": "bristol-myers squibb", "novo": "novo nordisk", "astra": "astrazeneca", "shire": "takeda", "nycomed": "takeda", "baxalta": "takeda",
 "bluefish": "bluefish", "orifarm": "orifarm", "stragen": "stragen", "vipharm": "vipharm", "leciva": "zentiva", "ivax": "teva", "tolife": "tolife", "roche": "roche", "hoffmann": "roche", "ucb": "ucb", "pierre": "pierre fabre", "leo": "leo pharma", "fresenius": "fresenius", "braun": "b. braun", "teofarma": "teofarma"}
BIG = set("""pfizer novartis sandoz roche sanofi msd merck gsk astrazeneca johnson bayer abbvie abbott lilly takeda bristol-myers|squibb boehringer|ingelheim novo|nordisk amgen gilead biogen teva viatris stada zentiva
 servier krka gedeon|richter fresenius b.|braun baxter ucb astellas daiichi menarini chiesi ipsen otsuka eisai grifols csl octapharma sun aurobindo accord intas cipla lupin reddy hikma glenmark zydus torrent organon reckitt haleon
 procter perrigo novonordisk almirall esteve ferring leo|pharma lundbeck angelini recordati zambon alfasigma pierre|fabre adamed polpharma polfa orion bausch alcon santen macleods wockhardt galderma vifor kern normon cinfa bial tecnimede medochemie""".replace("\n", " ").split())
BIG = {b.replace("|", " ") for b in BIG} | {"eg"}
def company(name):
    """(key, label): one key for all subsidiaries that share the leading name."""
    t = T.plain(re.sub(r"\(.*?\)", " ", name)).replace("&", " ").replace(".", "")
    w = [x for x in re.split(r"[^a-z0-9]+", t.split(",")[0]) if x]
    core = [x for x in w if x not in LEGAL and x not in SKIP] or [x for x in w if x not in LEGAL] or w or ["?"]
    if core[0] == "merck" and "sharp" in core: return "msd"
    if w[:3] == ["1", "a", "pharma"]: return "sandoz"
    if "gl" in w[:1] or w[:2] == ["g", "l"]: return "gl pharma"
    if core[0] in ALIAS: return ALIAS[core[0]]
    if core[0] in BIG or len(core) == 1: return core[0]
    return core[0] if len(core[0]) > 5 else " ".join(core[:2])


def demand():
    """Lots without offers per substance, from the newest results of the drug lots page."""
    d = json.loads(gzip.decompress(get("https://raw.githubusercontent.com/choripan-max/drug-lots/results/latest.json.gz")))
    n, scanned = collections.Counter(), ""; notices = collections.defaultdict(list)
    lands = {k["code"]: k["name"] for k in d["index.json"]}
    for k, v in d.items():
        if k == "index.json": continue
        scanned = max(scanned, v["scanned"]); n.update(l["substance"] for l in v["lots"] if l.get("substance"))
        for l in v["lots"]:
            if l.get("substance"): notices[l["substance"]].append([lands.get(k[:-5], k[:-5]), l["published"], l["url"], l["drug"][:160]])
    if not n: raise ValueError("no lots found")
    # per substance: lots per country, and the five newest notices
    tenders = {s: dict(lands=collections.Counter(x[0] for x in v).most_common(), newest=list({x[2]: x for x in sorted(v, key=lambda x: x[1])}.values())[::-1][:5]) for s, v in notices.items()}
    return n, scanned, tenders


def base(name):
    n = re.split(r"\s+(?=[\d<]|\d)|,", re.sub(r"\s+", " ", name))[0].strip(" -*")
    n = re.sub(r"\s(?:comprim|c[aá]psula|tablet|filmom|solu[cç]|pra[sš]ak|crema|gel\b|otopina|polvo|kapsul|tvrde|suspens|jarabe|pomada|inyect|injec|gélule|pommade|cr[eè]me).*$", "", n, flags=re.I) or name
    return n.title() if n.isupper() else n


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {"FRA": france, "ESP": spain, "PRT": portugal, "ITA": italy, "CZE": czechia, "HRV": croatia, "LVA": latvia}
    got = {}; old = {}
    for c in jobs:
        try: old[c] = json.loads((PREV / f"{c}.json").read_text("utf8"))
        except Exception: pass
    with cf.ThreadPoolExecutor(8) as ex:
        want = ex.submit(demand); run = {c: ex.submit(f) for c, f in jobs.items()}
        for c, f in run.items():
            try:
                u, t = f.result()
                if len(u) < 50 or (c in old and len(u) < old[c]["mas"] * .6): raise ValueError(f"only {len(u)} entries")
                got[c] = (u, t)
            except Exception as e: print("FAILED", c, repr(e)[:200])
        try: lots, lots_date, tenders = want.result()
        except Exception as e:
            print("FAILED tender demand", repr(e)[:200]); lots, lots_date = collections.Counter(), ""
            try: tenders = json.loads((PREV / "tenders.json").read_text("utf8"))
            except Exception: tenders = {}
            for d in old.values():
                lots_date = d.get("lots_date", "")
                for x in d["items"]: lots[x["substance"]] = max(lots[x["substance"]], x.get("lots", 0))
    if "PRT" in got and len(CENTRAL) < 500:
        print("FAILED PRT: too few central brands to filter it"); del got["PRT"]
    if "PRT" in got:
        keep = lambda n: base(n).lower() not in CENTRAL
        u, tt = got["PRT"]; got["PRT"] = ([m for m in u if keep(m["name"])], [x for x in tt if keep(x[1].split("|")[0])])
    size = collections.Counter(); seen = set(); sizes_old = {}
    for c, (u, t) in got.items():
        for h, i in t:
            k = (c, company(h), i)
            if k not in seen: seen.add(k); size[k[1]] += 1; size[(c, k[1])] += 1
    for c in old:
        if c not in got:
            for k, n in old[c]["portfolio"].items(): size[k] += n; size[(c, k)] += n
    index, everyone = [], {}
    for c in jobs:
        if c not in got:
            if c not in old: continue
            d = old[c]
        else:
            u, t = got[c]; groups = collections.OrderedDict(); before = {x["id"]: x.get("first_seen", "") for x in old.get(c, {}).get("items", [])}
            for m in u:
                _, kind, key, _ = T.detail(m["substance"]) if m["substance"] else ("", "", "", "")
                if not key and m["substance"]: key = re.sub(r"\s+", " ", m["substance"]).capitalize()[:140]
                cat = category(m["form"], m["name"]); b = base(m["name"])
                groups.setdefault((company(m["holder"]), m["holder"], b.lower(), cat, m["status"]), []).append((m, key, b, cat))
            unused = collections.Counter(company(h) for h in (m["holder"] for m in u)); items = []
            for (co, holder, _, cat, status), g in groups.items():
                m, key, b, _ = g[0]; ms = [x[0] for x in g]
                i = hashlib.md5("|".join((holder, b, cat, status)).encode()).hexdigest()[:12]
                s, why = score(co, size[co], unused[co], size[(c, co)], lots[key], m["proc"], m["date"])
                items.append(dict(id=i, name=b, substance=key, form=cat, holder=holder, company=co, size=group(co, size[co]), portfolio=size[co], status=status, count=len(ms),
                    strengths=list(dict.fromkeys(x["strength"] for x in ms if x["strength"]))[:8], date=min((x["date"] for x in ms if x["date"]), default=""),
                    since=min((x["since"] for x in ms if x["since"]), default=""), proc=m["proc"], url="" if c in ("PRT", "HRV", "ITA") else m["url"], unused=unused[co], here=size[(c, co)], lots=lots[key], score=s, why=why,
                    first_seen=before.get(i, TODAY if c in old else "")))
            items.sort(key=lambda x: (-x["score"], x["name"]))
            d = dict(scanned=TODAY, lots_date=lots_date, mas=len(u), total=len({i for _, i in t}), portfolio={k[1]: n for k, n in size.items() if isinstance(k, tuple) and k[0] == c}, items=items)
        # one record per line, so that later edits stay readable
        head = {k: v for k, v in d.items() if k != "items"}
        (OUT / f"{c}.json").write_text(json.dumps(head, ensure_ascii=False)[:-1] + ', "items": [\n' + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in d["items"]) + "\n]}", "utf8")
        fresh = sum(x["first_seen"] == TODAY for x in d["items"])
        index.append(dict(code=c, name=NAMES[c], items=len(d["items"]), mas=d["mas"], scanned=d["scanned"]))
        print(c, d["mas"], "MAs in", len(d["items"]), "products, of", d["total"], "| new", fresh, "| no substance", sum(not x["substance"] for x in d["items"]), "| other form", sum(x["form"] == "Other" for x in d["items"]))
    used = {x["substance"] for f in OUT.glob("???.json") for x in json.loads(f.read_text("utf8"))["items"] if x["lots"]}
    (OUT / "tenders.json").write_text("{\n" + ",\n".join(json.dumps(s, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":")) for s, v in sorted(tenders.items()) if s in used) + "\n}", "utf8")
    (OUT / "index.json").write_text(json.dumps(index), "utf8")


def group(co, n): return "Large" if co in BIG or n > 600 else "Medium" if n > 40 else "Small"
def score(co, n, unused, here, lots, proc, date):
    """0-100, how promising the MA looks for a cheap purchase and resale. A rule of thumb, not a price.
    Company size 40, share of its MAs unused in this country 20, tender lots without offers for the substance 20, procedure 10, age 10."""
    a = 0 if group(co, n) == "Large" else 40 if n <= 10 else 32 if n <= 40 else 24 if n <= 120 else 16 if n <= 300 else 8
    b = round(20 * unused / max(here, unused, 1)); c = min(20, round(4 * math.log2(1 + lots))); d = 10 if proc == "National" else 5
    y = (datetime.date.today() - datetime.date.fromisoformat(date)).days / 365.25 if date else None
    e = 5 if y is None else -25 if y < 3 else 10 if y < 15 else 6 if y < 25 else 3
    return max(0, a + b + c + d + e), [a, b, c, d, e]


if __name__ == "__main__": main()
