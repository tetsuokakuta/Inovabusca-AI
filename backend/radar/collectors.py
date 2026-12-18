"""Coleta: lê a página 'editais abertos' de cada fonte e descobre chamadas + PDFs."""
import os, re, time, logging
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse, parse_qs
import urllib.robotparser as robotparser
import requests
from bs4 import BeautifulSoup
from . import config

log = logging.getLogger("radar.collect")
INCLUDE = r"edital|editais|regulamento|chamada|chamamento|sele[cç][aã]o p[uú]blica|desafio|programa|call" \
          r"|(organiza|realiza|promo)[cç][aã]o de (eventos?|reuni)|eventos? (cient|t[eé]cnic|tecnol[oó]g)|proeventos|paep"
GENERICO = r"^(saiba mais|leia mais|ver (mais|detalhes|edital|chamada)|detalhes|acesse( aqui)?|abrir|chamada|edital)$"
# o buscador traz muita vaga de emprego e notícia velha: isto nunca é edital de fomento
EXCLUDE_BUSCA = r"est[aá]gi|trainee|jovem aprendiz|vagas? de emprego|\bvagas\b|concurso p[uú]blico|olimp[ií]ada|resultado|contemplad|anuncia (os )?(vencedor|selecionad)"
EXCLUDE = r"resultado|homologa|retifica|errata|encerrad|anterior|cookie|login|privacidade|acessibilidade|mapa do site"
_robots = {}

@dataclass
class RawItem:
    source_id: str
    titulo: str
    url_pagina: str
    url_pdf: str | None
    contexto: str          # texto ao redor do link na listagem (usado no check 1)
    texto: str = ""        # texto da própria página, quando não há PDF (pagina_unica)
    via_busca: bool = False  # achado pelo buscador (a página da fonte não foi visitada)

def allowed(url: str) -> bool:
    p = urlparse(url); base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = robotparser.RobotFileParser(); rp.set_url(base + "/robots.txt")
        try: rp.read()
        except Exception: rp = None
        _robots[base] = rp
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(config.USER_AGENT, url)

def fetch(url: str, render: str = "http", tries: int = 3) -> str:
    if not allowed(url):
        raise PermissionError(f"robots.txt bloqueia {url}")
    if render == "js":                      # portais renderizados em JavaScript (opcional)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(); pg = b.new_page(user_agent=config.USER_AGENT)
            pg.goto(url, wait_until="networkidle", timeout=45000); html = pg.content(); b.close()
            return html
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=30)
            r.raise_for_status(); return r.text
        except Exception as e:
            last = e; time.sleep(2 * (k + 1))
    raise last

def _titulo_do_card(a) -> str:
    """Link genérico ("Saiba mais"): usa o título do cartão em que ele está."""
    no = a
    for _ in range(8):
        no = no.parent
        if no is None: return ""
        hs = no.find_all(re.compile(r"^h[1-6]$"))
        if hs: return hs[0].get_text(" ", strip=True) if len(hs) == 1 else ""
    return ""

def _pdf_direto(u: str) -> str:
    """Visualizadores do tipo /files/x?url=https://.../edital.pdf: devolve o PDF em si."""
    alvo = parse_qs(urlparse(u).query).get("url", [""])[0]
    return alvo if alvo.startswith("http") and ".pdf" in alvo.lower() else u

def _pdf_in(html: str, base: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    links = [(_pdf_direto(urljoin(base, a["href"])), a.get_text(" ", strip=True)) for a in soup.find_all("a", href=True) if ".pdf" in a["href"].lower()]
    pdfs = [u for u, _ in links]
    # algumas fontes chamam o documento de "regulamento": vale o nome do arquivo ou o texto do link
    pref = [u for u, t in links if re.search(r"edital|chamada|regulamento|chamamento", u + " " + t, re.I)]
    return (pref or pdfs or [None])[0]

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"

def buscar(src: dict) -> list[RawItem]:
    """Caminho 1: consulta um buscador (Brave Search API) em vez de visitar o site.
    Usado onde o site proíbe robôs ou recusa conexões de fora do Brasil.
    Só lê título, link e resumo que o buscador já indexou."""
    chave = os.getenv("BRAVE_API_KEY", "")
    if not chave:
        raise RuntimeError("busca desligada: falta o segredo BRAVE_API_KEY no GitHub")
    cab = {"Accept": "application/json", "X-Subscription-Token": chave}
    params = {"q": src["busca"], "country": "BR", "count": 20,
              "freshness": src.get("frescor", "py"), "extra_snippets": "true"}
    r = requests.get(BRAVE_URL, timeout=30, params=params, headers=cab)
    if r.status_code == 422:                 # parâmetro recusado: tenta só com o essencial
        log.warning("buscador recusou parâmetros (%s): %s", src["id"], r.text[:300])
        time.sleep(1.2)
        r = requests.get(BRAVE_URL, timeout=30, params={"q": src["busca"], "count": 20}, headers=cab)
    if r.status_code >= 400:
        raise RuntimeError(f"buscador respondeu {r.status_code}: {r.text[:200]}")
    time.sleep(1.2)                        # limite de requisições por segundo do plano
    inc = re.compile(src.get("include") or INCLUDE, re.I)
    exc = re.compile(src.get("exclude") or EXCLUDE, re.I)
    items, seen = [], set()
    for res in (r.json().get("web") or {}).get("results", []):
        url, titulo = res.get("url", ""), BeautifulSoup(res.get("title", ""), "html.parser").get_text(" ", strip=True)
        resumo = " ".join(BeautifulSoup(t, "html.parser").get_text(" ", strip=True)
                          for t in [res.get("description", "")] + (res.get("extra_snippets") or []))
        tudo = f"{titulo} {resumo} {url}"
        if not url or url in seen or not (inc.search(titulo + " " + resumo) or inc.search(url)) or exc.search(titulo) or exc.search(url):
            continue
        if re.search(EXCLUDE_BUSCA, titulo, re.I) or re.search(EXCLUDE_BUSCA, url, re.I):
            continue
        if src.get("exige") and not re.search(src["exige"], tudo, re.I):   # tem de falar da própria fonte
            continue
        seen.add(url)
        pdf = url if url.lower().split("?")[0].endswith(".pdf") else None
        # Termos da Brave: as respostas não podem ser guardadas. Título e resumo só servem
        # para filtrar e ler o prazo agora; o que fica gravado é o link da página oficial.
        items.append(RawItem(src["id"], titulo, url, pdf, "", resumo, via_busca=True))
        if len(items) >= src.get("max_itens", 15): break
    return items

def collect(src: dict) -> list[RawItem]:
    if src.get("modo") == "busca":
        return buscar(src)
    try:
        html = fetch(src["url_aba"], src.get("render", "http"))
    except (requests.ConnectionError, requests.Timeout) as e:
        if src.get("busca") and os.getenv("BRAVE_API_KEY"):   # site fora de alcance: usa o buscador
            log.warning("%s fora de alcance (%s): usando o buscador", src["id"], type(e).__name__)
            return buscar(src)
        raise
    soup = BeautifulSoup(html, "html.parser")
    if src.get("pagina_unica"):             # a própria página é a oportunidade (ex.: auxílio em fluxo contínuo)
        texto = (soup.find("main") or soup).get_text("\n", strip=True)
        return [RawItem(src["id"], src["titulo"], src["url_aba"], None, "", texto)]
    inc = re.compile(src.get("include") or INCLUDE, re.I)
    exc = re.compile(src.get("exclude") or EXCLUDE, re.I)
    items, seen = [], set()
    for a in soup.select(src.get("link_selector") or "a"):
        href, txt = a.get("href"), a.get_text(" ", strip=True)
        if re.match(GENERICO, txt, re.I): txt = _titulo_do_card(a)
        if not href or len(txt) < 12 or href.startswith(("#", "mailto:", "javascript:")): continue
        url = urljoin(src["url_aba"], href)
        if url in seen or not (inc.search(txt) or inc.search(url)) or exc.search(txt) or exc.search(url): continue
        seen.add(url)
        ctx = (a.find_parent(["li", "article", "tr", "div"]) or a).get_text(" ", strip=True)[:600]
        pdf = url if url.lower().split("?")[0].endswith(".pdf") else None
        if not pdf and len(items) < src.get("max_itens", 15):
            try:
                time.sleep(1.0)               # cortesia com o servidor
                pdf = _pdf_in(fetch(url, src.get("render", "http")), url)
            except Exception as e:
                log.warning("detalhe falhou %s: %s", url, e)
        items.append(RawItem(src["id"], txt, url, pdf, ctx))
        if len(items) >= src.get("max_itens", 15): break
    return items
