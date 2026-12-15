"""Coleta: lê a página 'editais abertos' de cada fonte e descobre chamadas + PDFs."""
import re, time, logging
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

def collect(src: dict) -> list[RawItem]:
    html = fetch(src["url_aba"], src.get("render", "http"))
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
