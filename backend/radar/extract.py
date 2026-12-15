"""Extração de campos do texto do edital (PDF). Heurística: o curador sempre revisa."""
import io, re, datetime as dt
import requests
from . import config

MESES = {"janeiro":1,"fevereiro":2,"março":3,"marco":3,"abril":4,"maio":5,"junho":6,"julho":7,
         "agosto":8,"setembro":9,"outubro":10,"novembro":11,"dezembro":12}
TEMAS = {
 "Transição Energética": r"transi[cç][aã]o energ[eé]tica", "Descarbonização": r"descarboniza|carbono neutro|captura de carbono|ccus",
 "Hidrogênio Verde": r"hidrog[eê]nio", "Bioeconomia": r"bioeconomia|biodiversidade|bioativo", "Inteligência Artificial": r"intelig[eê]ncia artificial|machine learning",
 "Cibersegurança": r"ciberseguran|criptografia", "Saúde": r"sa[uú]de|biof[aá]rmaco|dispositivo m[eé]dico", "Agtech": r"agroneg[oó]cio|agricultura|agtech",
 "Mineração": r"minera[cç][aã]o|min[eé]rio", "Economia Circular": r"economia circular|reciclagem|res[ií]duos", "Subsea": r"subsea|submarin|offshore",
 "Robótica": r"rob[oó]tica|automa[cç][aã]o industrial", "Energias Renováveis": r"solar|e[oó]lica|renov[aá]vel", "Materiais Avançados": r"materiais avan[cç]ados|nanomaterial|biomaterial",
}
# apoio à organização de eventos científicos (não confundir com "eventos climáticos")
EVENTO = (r"(organiza|realiza|promo)[cç][aã]o de (eventos?|congressos?|reuni[aã]o|reuni[oõ]es)(?! (clim|extrem|advers))"
          r"|apoio a eventos?(?! (clim|extrem|advers))|eventos? (de car[aá]ter )?(t[eé]cnico-)?cient[ií]fic|proeventos|\bPAEP\b")
FLUXO = r"fluxo cont[ií]nuo|qualquer [eé]poca do ano"
PORTES = {"MEI": r"\bMEI\b|microempreendedor", "ME": r"microempresa|\bME\b|startup", "EPP": r"pequeno porte|\bEPP\b|startup",
          "Média Empresa": r"m[eé]dia empresa|m[eé]dio porte", "Grande Empresa": r"grande empresa|grande porte",
          "ICT / Pesquisador": r"\bICT\b|institui[cç][oõ]es? de ci[eê]ncia|pesquisador|universidade"}
UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
DEADLINE_CTX = r"submiss|inscri[cç]|envio d[ea]s? propostas|prazo|data limite|at[eé] (?:o dia|as|às)|encerramento|recebimento"

def download_pdf_text(url: str, max_pages: int = 60, max_mb: int = 25) -> str:
    from pypdf import PdfReader
    r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=60, stream=True)
    r.raise_for_status()
    data = r.raw.read(max_mb * 1024 * 1024 + 1, decode_content=True)
    if len(data) > max_mb * 1024 * 1024: raise ValueError("PDF acima do limite")
    rd = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in rd.pages[:max_pages])

def _dates(text):
    out = []
    for m in re.finditer(r"(\d{1,2})/(\d{1,2})/(\d{4})", text):
        try: out.append((dt.date(int(m[3]), int(m[2]), int(m[1])), m.start()))
        except ValueError: pass
    for m in re.finditer(r"(\d{1,2})\s*(?:º)?\s*de\s+([a-zçã]+)\s+de\s+(\d{4})", text, re.I):
        mes = MESES.get(m[2].lower())
        if mes:
            try: out.append((dt.date(int(m[3]), mes, int(m[1])), m.start()))
            except ValueError: pass
    return out

def find_deadline(text: str):
    cands = []
    for d, pos in _dates(text):
        ctx = re.split(r"\.\s|\n|;", text[max(0, pos-140):pos])[-1]      # só a frase em que a data aparece
        if re.search(DEADLINE_CTX, ctx, re.I) and not re.search(r"resultado|divulga|homologa|assinatura|contrata|in[ií]cio d", ctx, re.I):
            cands.append(d)
    return max(cands) if cands else None

def _money(text):
    res = []
    for m in re.finditer(r"R\$\s*([\d\.]+(?:,\d{1,2})?)(\s*(milh[õo]es|milh[ãa]o|bilh[õo]es|bilh[ãa]o|mil)\b)?", text, re.I):
        try: v = float(m[1].replace(".", "").replace(",", "."))
        except ValueError: continue
        u = (m[3] or "").lower()
        v *= 1e9 if u.startswith("bilh") else 1e6 if u.startswith("milh") else 1e3 if u == "mil" else 1
        res.append((v, m.start()))
    return res

def _near(text, pat, lo=0):
    vals = []
    for v, pos in _money(text):
        ctx = re.split(r"\.\s|\n|;", text[max(0, pos-120):pos])[-1] + text[pos:pos+25]   # frase do valor
        if v >= lo and re.search(pat, ctx, re.I): vals.append(v)
    return max(vals) if vals else 0

def extract_fields(text: str, titulo: str = "") -> dict:
    low = (titulo + " " + text).lower()
    deadline = find_deadline(text)
    trl = re.search(r"TRL\s*(\d)\s*(?:a|-|ao|até)\s*(?:TRL\s*)?(\d)", text, re.I)
    contra_no = re.search(r"(dispensa|isen[cç][aã]o|n[aã]o (?:exige|h[aá]) contrapartida|sem contrapartida)", text, re.I)
    contra_sim = re.search(r"contrapartida", text, re.I)
    ict_obrig = re.search(r"(parceria|coopera[cç][aã]o|associa[cç][aã]o).{0,50}ICT.{0,50}obrigat|obrigatori\w+.{0,60}ICT", text, re.I | re.S)
    portes = [p for p, pat in PORTES.items() if re.search(pat, text, re.I)]
    ufs = sorted({u for u in UFS if re.search(rf"\b{u}\b", titulo)})
    evento = bool(re.search(EVENTO, titulo, re.I))       # só o título: o corpo de qualquer edital cita eventos
    temas = [t for t, pat in TEMAS.items() if re.search(pat, low)]
    if evento: portes, temas = ["ICT / Pesquisador"], ["Eventos Científicos"] + temas
    return {
        "deadline": deadline, "evento": evento,
        "fluxo_continuo": deadline is None and bool(re.search(FLUXO, text, re.I)),
        "teto": _near(text, r"por projeto|por proposta|valor m[aá]ximo|limite|teto|at[eé] R\$", 10_000),
        "minimo": _near(text, r"m[ií]nimo", 10_000),
        "global": _near(text, r"total|global|dispon[ií]ve|recursos", 100_000),
        "trl": f"TRL {trl[1]} a {trl[2]}" if trl else "Não informado",
        "exige_contrapartida": bool(contra_sim and not contra_no),
        "parceria_ict_obrigatoria": bool(ict_obrig),
        "portes": portes or ["ME", "EPP", "Média Empresa", "ICT / Pesquisador"],
        "temas": temas[:6],
        "uf": ufs[0] if len(ufs) == 1 else "Nacional",
        "objetivo": (re.search(r"(?:objetivo|objeto)[:\s]+(.{60,400}?)\.\s", text, re.I | re.S) or [None, ""])[1].replace("\n", " ").strip(),
        "texto_ok": len(text.strip()) > 300,
    }
