import datetime as dt, os, importlib
import pytest
from radar import extract, doublecheck, match, collectors

TEXTO = """CHAMADA PÚBLICA FINEP 2026 - Bioeconomia. Objetivo: apoiar projetos de pesquisa aplicada em bioeconomia e biodiversidade
com foco em economia circular e resíduos. O valor máximo por projeto é de R$ 3,5 milhões. Recursos totais disponíveis: R$ 120 milhões.
Valor mínimo de R$ 400.000,00. Poderão participar ME, EPP e ICT. É dispensada contrapartida financeira. Nível de maturidade TRL 3 a 7.
O prazo para submissão de propostas vai até 21/01/2027. Divulgação do resultado em 15/03/2027. """ + "x" * 300

def test_extract():
    f = extract.extract_fields(TEXTO, "Chamada FINEP Bioeconomia")
    assert f["deadline"] == dt.date(2027, 1, 21)
    assert f["teto"] == 3_500_000 and f["global"] == 120_000_000 and f["minimo"] == 400_000
    assert not f["exige_contrapartida"] and f["trl"] == "TRL 3 a 7"
    assert {"ME", "EPP", "ICT / Pesquisador"} <= set(f["portes"]) and "Bioeconomia" in f["temas"]

def test_data_por_extenso():
    assert extract.find_deadline("Inscrições até 12 de janeiro de 2027.") == dt.date(2027, 1, 12)

def item(ctx="Chamada aberta"):
    return collectors.RawItem("finep", "Chamada X", "http://x/p", "http://x/a.pdf", ctx)

def test_doublecheck_ok_e_bloqueios():
    hoje = dt.date(2026, 12, 15)
    ok = doublecheck.run(item(), extract.extract_fields(TEXTO), "Abertas", "http://u", hoje)
    assert ok["aprovado"]
    vencido = doublecheck.run(item(), extract.extract_fields(TEXTO), "Abertas", "http://u", dt.date(2027, 2, 1))
    assert not vencido["aprovado"] and "vencido" in vencido["motivoBloqueio"]
    semdata = doublecheck.run(item(), extract.extract_fields("sem datas " * 80), "Abertas", "http://u", hoje)
    assert not semdata["aprovado"]
    enc = doublecheck.run(item("Edital ENCERRADO"), extract.extract_fields(TEXTO), "Abertas", "http://u", hoje)
    assert not enc["aprovado"]

def test_match():
    ed = {"uf": "Nacional", "portes": ["EPP"], "minimoProjeto": 400000, "tetoProjeto": 3500000, "exigeContrapartidaFinanceira": False,
          "parceriaIct": "Opcional", "temas": ["Subsea", "Descarbonização"]}
    tap = {"uf": "RJ", "porte": "EPP", "orcamentoDesejado": 1_600_000, "possuiParceriaIct": True, "palavrasChave": "Descarbonização, Subsea", "titulo": "", "descricao": ""}
    assert match.score_edital(ed, tap)["score"] >= 90

def test_regulamento(monkeypatch):
    paginas = {"http://f/abertos": '<li><a href="/apoio">Regulamento do apoio 2027</a></li>',
               "http://f/apoio": '<a href="/doc/anexo.pdf">Anexo I</a><a href="/doc/123.pdf">Regulamento</a>'}
    monkeypatch.setattr(collectors, "fetch", lambda u, r="http": paginas[u])
    monkeypatch.setattr(collectors.time, "sleep", lambda s: None)
    achados = collectors.collect({"id": "f", "url_aba": "http://f/abertos"})
    assert [i.url_pdf for i in achados] == ["http://f/doc/123.pdf"]

def test_eventos_cientificos(monkeypatch):
    ev = lambda t: extract.extract_fields("", t)["evento"]
    assert ev("EDITAL FAPERGS 07/2026 – AUXÍLIO PARA ORGANIZAÇÃO DE EVENTOS (AOE)")
    assert ev("007/2026 - Organização de Eventos de Caráter Técnico-Científico - OET 3ª Entrada")
    assert ev("Chamada CNPq Nº 34/2026 - Auxílio à Promoção de Eventos Científicos, Tecnológicos e/ou de Inovação - ARC")
    assert ev("FAPESP — Auxílio à Organização de Reunião Científica") and ev("Programa de Apoio a Eventos no País (PAEP)")
    assert not ev("Chamada CT-HIDRO Nº 27/2026 – Vulnerabilidades em Eventos Climáticos Extremos")
    assert not ev("EDITAL FAPERGS 08/2026 - AUXÍLIO RECÉM-DOUTOR ou RECÉM-CONTRATADO – ARD/ARC")
    # cartão com link "Saiba Mais" e PDF atrás de visualizador, como na FAPEMIG
    paginas = {"http://f/chamadas": '<div><div><span>Aberta</span><h2>007/2026 - Organização de Eventos - OET</h2></div><div><a href="/chamadas/oet">Saiba Mais</a></div></div>',
               "http://f/chamadas/oet": '<a href="/files/x?title=c&url=https://api.f/chamada-07.pdf">Chamada 007/2026</a>'}
    monkeypatch.setattr(collectors, "fetch", lambda u, r="http": paginas[u])
    monkeypatch.setattr(collectors.time, "sleep", lambda s: None)
    i, = collectors.collect({"id": "f", "url_aba": "http://f/chamadas"})
    assert i.titulo.startswith("007/2026") and i.url_pdf == "https://api.f/chamada-07.pdf"

def test_fluxo_continuo(monkeypatch):
    monkeypatch.setattr(collectors, "fetch", lambda u, r="http": "<main>" + "A solicitação pode ser feita em qualquer época do ano. " * 10 + "</main>")
    src = {"id": "fe", "url_aba": "http://f/aux", "pagina_unica": True, "titulo": "Auxílio à Organização de Reunião Científica"}
    i, = collectors.collect(src); f = extract.extract_fields(i.texto, i.titulo)
    assert f["evento"] and f["fluxo_continuo"] and doublecheck.run(i, f, "Aux", "http://u")["aprovado"]

def test_fluxo_completo(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DB", str(tmp_path / "t.db")); monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    from radar import config; importlib.reload(config)
    from radar import db, pipeline, api; [importlib.reload(m) for m in (db, pipeline, api)]
    from fastapi.testclient import TestClient
    amanha = (dt.date.today() + dt.timedelta(days=40)).strftime("%d/%m/%Y")
    texto = TEXTO.replace("21/01/2027", amanha)
    monkeypatch.setattr(pipeline.collectors, "collect", lambda src: [collectors.RawItem(src["id"], "Chamada Bioeconomia FINEP", "http://f/1", "http://f/1.pdf", "aberta")])
    monkeypatch.setattr(pipeline.extract, "download_pdf_text", lambda u: texto)
    with TestClient(api.app) as cl:
        H = {"Authorization": "Bearer segredo"}
        tap = {"uf": "SP", "porte": "ME", "orcamentoDesejado": 800000, "possuiParceriaIct": True, "palavrasChave": "Bioeconomia, Biodiversidade", "titulo": "Bio", "descricao": ""}
        tk = cl.post("/api/subscribers", json={"nome": "Ana", "email": "Ana@x.com", "nomeProjeto": "Bio", "tap": tap, "minScore": 70}).json()["token"]
        assert cl.get("/api/admin/overview").status_code == 401
        pipeline.run_all(["finep"])
        ov = cl.get("/api/admin/overview", headers=H).json(); assert len(ov["pending"]) == 1
        assert cl.get("/api/public").json()["editais"] == []          # nada público antes da curadoria
        eid = ov["pending"][0]["id"]
        assert cl.post(f"/api/admin/pending/{eid}/approve", headers=H, json={"parecer": "ok", "curador": "Tetsuo"}).status_code == 200
        assert len(cl.get("/api/public").json()["editais"]) == 1
        al = cl.get("/api/alerts", params={"email": "ana@x.com", "token": tk}).json()
        assert len(al) == 1 and al[0]["score"] >= 70
        assert cl.get("/api/alerts", params={"email": "ana@x.com", "token": "errado"}).status_code == 401
        pipeline.run_all(["finep"]); assert len(cl.get("/api/alerts", params={"email": "ana@x.com", "token": tk}).json()) == 1  # sem duplicar

def test_robo_estado_json(tmp_path, monkeypatch):
    """O robô diário guarda o estado no JSON e não duplica editais entre execuções."""
    from radar import config, estado, collectors as col
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "r.db"))
    caminho = str(tmp_path / "dados" / "editais-robo.json")
    def falso(src):
        if src["id"] != "finep": raise RuntimeError("fonte fora do ar")
        return [col.RawItem("finep", "Chamada Bioeconomia", "http://x/p1", None, "aberta", TEXTO)]
    monkeypatch.setattr(col, "collect", falso)
    r1 = estado.rodar(caminho, ["finep", "cnpq"])
    import json
    d = json.load(open(caminho, encoding="utf-8"))
    assert len(d["editais"]) == 1 and d["editais"][0]["payload"]["orgao"]
    assert r1["fontes"]["finep"]["novos"] == 1 and r1["fontes"]["cnpq"]["erros"] == 1
    assert [f for f in d["fontes"] if f["id"] == "cnpq"][0]["ultimo_erro"]
    os.remove(config.DB_PATH)                       # nova máquina do GitHub: só o JSON sobrevive
    r2 = estado.rodar(caminho, ["finep"])
    d2 = json.load(open(caminho, encoding="utf-8"))
    assert r2["fontes"]["finep"]["novos"] == 0 and len(d2["editais"]) == 1 and len(d2["execucoes"]) == 2

def test_busca_pelo_buscador(tmp_path, monkeypatch):
    """Fontes que proíbem robôs: o item vem do buscador e vai à curadoria marcado; prazo vencido fica de fora."""
    from radar import config, estado, collectors as col
    import json
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "r.db"))
    monkeypatch.setenv("BRAVE_API_KEY", "teste")
    class R:
        status_code, text = 200, ""
        def __init__(s, d): s.d = d
        def raise_for_status(s): pass
        def json(s): return s.d
    pedidos = []
    def get(url, **kw):
        pedidos.append(kw["params"]["q"])
        return R({"web": {"results": [
            {"url": "https://vale.com/chamada-x", "title": "Chamada <b>Vale</b> Inovação Aberta 2027",
             "description": "Inscrições até 20/03/2027 para startups.", "extra_snippets": ["Desafio de mineração"]},
            {"url": "https://vale.com/chamada-velha", "title": "Chamada Vale 2025", "description": "Inscrições até 10/01/2025."},
            {"url": "https://vale.com/cookies", "title": "Política de cookies", "description": "cookie"}]}})
    monkeypatch.setattr(col.requests, "get", get)
    monkeypatch.setattr(col.time, "sleep", lambda s: None)
    caminho = str(tmp_path / "e.json")
    estado.rodar(caminho, ["vale-itv"])
    d = json.load(open(caminho, encoding="utf-8"))
    st = {e["url_origem"]: (e["status"], e["payload"].get("viaBusca")) for e in d["editais"]}
    assert st["https://vale.com/chamada-x"] == ("pending", True)
    assert st["https://vale.com/chamada-velha"][0] == "quarantined" and len(st) == 2
    # nada do texto do buscador fica gravado (termos da Brave): só o link
    bruto = json.dumps(d, ensure_ascii=False)
    assert "Inovação Aberta 2027" not in bruto and "startups" not in bruto and "mineração" not in bruto
    assert pedidos and "site:vale.com" in pedidos[0]

def test_busca_sem_chave_registra_erro(tmp_path, monkeypatch):
    from radar import config, estado
    import json
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "r.db"))
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    caminho = str(tmp_path / "e.json")
    r = estado.rodar(caminho, ["natura"])
    assert r["fontes"]["natura"]["erros"] == 1
    assert "BRAVE_API_KEY" in [f for f in json.load(open(caminho))["fontes"] if f["id"] == "natura"][0]["ultimo_erro"]

def test_busca_filtra_ruido(monkeypatch):
    from radar import collectors as col
    monkeypatch.setenv("BRAVE_API_KEY", "x"); monkeypatch.setattr(col.time, "sleep", lambda s: None)
    class R:
        status_code, text = 200, ""
        def json(s): return {"web": {"results": [
            {"url": "https://x.com/a", "title": "Gerdau abre inscrições para programa de estágio", "description": "chamada"},
            {"url": "https://x.com/b", "title": "Desafio de inovação aberta da ABDI", "description": "chamada aberta"},
            {"url": "https://x.com/c", "title": "Gerdau Next lança chamada para startups", "description": "inscrições até 10/03/2027"}]}}
    monkeypatch.setattr(col.requests, "get", lambda *a, **k: R())
    itens = col.buscar({"id": "gerdau", "busca": "q", "exige": "gerdau"})
    assert [i.url_pagina for i in itens] == ["https://x.com/c"]
