"""Orquestra: coletar -> extrair -> duplo check -> fila de curadoria / quarentena -> publicar -> alertar."""
import datetime as dt, hashlib, json, logging, os, re
from . import db, collectors, extract, doublecheck, match, notify

log = logging.getLogger("radar.pipeline")
now = lambda: dt.datetime.now().isoformat(timespec="seconds")

def build_payload(src: dict, item, f: dict, dc: dict, today: dt.date) -> dict:
    d = f["deadline"]
    nome_pdf = (item.url_pdf or "").split("/")[-1].split("?")[0] or "edital.pdf"
    return {
        "id": f"{src['id']}-{hashlib.sha1(item.url_pagina.encode()).hexdigest()[:8]}",
        "titulo": item.titulo, "orgao": src["nome"], "connectorId": src["id"], "uf": f["uf"] if src["uf"] == "Nacional" else src["uf"],
        "esfera": src["esfera"], "modalidade": "Apoio a Eventos Científicos" if f["evento"] else "A classificar (curadoria)", "status": "Aberto", "duploCheck": dc,
        "fluxoContinuo": f["fluxo_continuo"], "diasRestantes": (d - today).days if d else 9999 if f["fluxo_continuo"] else 0, "dataLimite": d.isoformat() if d else "",
        "cronograma": [{"etapa": "Data Limite de Submissão de Propostas", "data": d.strftime("%d/%m/%Y")}] if d else [],
        "tetoProjeto": f["teto"], "minimoProjeto": f["minimo"], "recursoGlobal": f["global"],
        "exigeContrapartidaFinanceira": f["exige_contrapartida"],
        "resumoContrapartida": "Exige contrapartida (conferir)" if f["exige_contrapartida"] else "Sem contrapartida identificada",
        "detalhesContrapartida": "Extraído automaticamente do PDF — conferir no regulamento.",
        "parceriaIct": "Obrigatória" if f["parceria_ict_obrigatoria"] else "Opcional",
        "trl": f["trl"], "portes": f["portes"], "temas": f["temas"],
        "resumoObjetivo": f["objetivo"] or "Resumo não identificado automaticamente — preencher na curadoria.",
        "despesasFinanciaveis": [], "pontosAtencao": ["Campos extraídos automaticamente: conferir valores, porte e contrapartida no PDF."],
        "linkPortal": item.url_pagina, "linkPdf": item.url_pdf or item.url_pagina, "nomeArquivoPdf": nome_pdf,
        "parecerCuradorSugerido": "Elegibilidade, cronograma e rubricas conferidos no regulamento oficial.",
    }

def quarantine_row(p: dict, dc: dict) -> dict:
    return {"id": f"q-{p['id']}", "orgao": p["orgao"], "uf": p["uf"], "titulo": p["titulo"], "abaVerificada": dc["abaOficialUrl"],
            "check1Status": "PASSOU" if dc["check1AbaAbertos"].startswith("Confirmado") else "FALHOU",
            "check2Status": "PASSOU" if dc["check2VigenciaPdf"].startswith("Vigência validada") else "FALHOU",
            "motivoBloqueio": dc["motivoBloqueio"], "timestamp": dc["dataCheck"], "acaoTomada": "Bloqueado automaticamente"}

def run_source(c, src: dict, today: dt.date) -> dict:
    stats = {"achados": 0, "novos": 0, "pendentes": 0, "bloqueados": 0, "erros": 0}
    try:
        items = collectors.collect(src)
    except Exception as e:
        c.execute("UPDATE sources SET ultimo_erro=?, ultima_sync=? WHERE id=?", (str(e)[:300], now(), src["id"]))
        stats["erros"] += 1; return stats
    stats["achados"] = len(items)
    for it in items:
        pid = f"{src['id']}-{hashlib.sha1(it.url_pagina.encode()).hexdigest()[:8]}"
        if c.execute("SELECT 1 FROM editais WHERE id=?", (pid,)).fetchone():
            c.execute("UPDATE editais SET last_seen=? WHERE id=?", (now(), pid)); continue
        try:
            text = extract.download_pdf_text(it.url_pdf) if it.url_pdf else it.texto
        except Exception as e:
            log.warning("PDF falhou %s: %s", it.url_pdf, e); text = it.texto
        f = extract.extract_fields(text, it.titulo)
        dc = doublecheck.run(it, f, src["aba_monitorada"], src["url_aba"], today)
        p = build_payload(src, it, f, dc, today)
        if it.via_busca:
            # Achado pelo buscador: o robô não leu o regulamento. Só fica de fora se o prazo
            # lido no resumo já venceu; o resto vai à curadoria marcado para conferência manual.
            vencido = bool(f["deadline"] and f["deadline"] < today)
            # Termos da Brave: nada do resultado (título, resumo, valores) é gravado.
            # Fica só o link oficial e o nome da fonte; a curadoria preenche o resto.
            host = it.url_pagina.split("//")[-1].split("/")[0]
            p.update({"titulo": f"Possível chamada de {src['nome']} ({host}): abrir o link para conferir",
                      "resumoObjetivo": "Encontrado pelo buscador. Abra o link oficial e preencha os dados na curadoria.",
                      "tetoProjeto": 0, "minimoProjeto": 0, "recursoGlobal": 0, "temas": [], "trl": "Não informado",
                      "dataLimite": "", "diasRestantes": 0, "cronograma": [], "fluxoContinuo": False,
                      "linkPdf": it.url_pagina, "nomeArquivoPdf": ""})
            p["viaBusca"] = True
            p["pontosAtencao"] = ["Encontrado pelo buscador: o site da fonte não permite robôs ou não respondeu. "
                                  "Abra o link e confira prazo, valores e regras antes de publicar."]
            st, q = ("quarantined", quarantine_row(p, dc)) if vencido else ("pending", None)
        else:
            st, q = ("pending", None) if dc["aprovado"] else ("quarantined", quarantine_row(p, dc))
        c.execute("INSERT INTO editais VALUES(?,?,?,?,?,?,?,?,?)",
                  (p["id"], src["id"], it.url_pagina, st, db.j(p), db.j(q) if q else None, now(), now(), p["dataLimite"]))
        stats["novos"] += 1; stats["pendentes" if st == "pending" else "bloqueados"] += 1
    n_open = c.execute("SELECT COUNT(*) FROM editais WHERE source_id=? AND status='published'", (src["id"],)).fetchone()[0]
    c.execute("UPDATE sources SET ultima_sync=?, ultimo_erro=NULL, abertos=? WHERE id=?", (now(), n_open, src["id"]))
    return stats

def expire_old(c, today=None):
    today = (today or dt.date.today()).isoformat()
    c.execute("UPDATE editais SET status='expired' WHERE status IN ('published','pending') AND data_limite<>'' AND data_limite<?", (today,))

def run_all(only: list[str] | None = None) -> dict:
    db.init(); c = db.conn(); today = dt.date.today(); started = now(); resumo = {}
    cfg = db.load_sources_cfg()
    ativos = {r["id"] for r in c.execute("SELECT id FROM sources WHERE ativo=1")}
    pular_brasil = os.getenv("RADAR_PULAR_REDE_BRASIL") == "1"   # quem cuida delas é o robô no Brasil
    for sid, src in cfg.items():
        if sid not in ativos or (only and sid not in only): continue
        if pular_brasil and src.get("rede") == "brasil" and not only: continue
        resumo[sid] = run_source(c, src, today); c.commit()
    expire_old(c, today)
    c.execute("INSERT INTO runs(started,finished,resumo) VALUES(?,?,?)", (started, now(), db.j(resumo))); c.commit(); c.close()
    log.info("execução concluída: %s", resumo); return resumo

# ---------- curadoria ----------
def approve(c, eid: str, parecer: str, curador: str, overrides: dict | None = None) -> dict:
    row = c.execute("SELECT payload FROM editais WHERE id=? AND status='pending'", (eid,)).fetchone()
    if not row: raise KeyError(eid)
    p = json.loads(row["payload"]); p.update(overrides or {})
    p["curadoria"] = {"aprovado": True, "parecerTecnico": parecer or p.get("parecerCuradorSugerido", ""),
                      "revisadoEm": "Agora mesmo", "curadorNome": curador}
    c.execute("UPDATE editais SET status='published', payload=?, data_limite=? WHERE id=?", (db.j(p), p.get("dataLimite", ""), eid))
    c.commit(); dispatch_alerts(c, p); return p

def reject(c, eid: str, motivo: str, curador: str):
    row = c.execute("SELECT payload FROM editais WHERE id=? AND status='pending'", (eid,)).fetchone()
    if not row: raise KeyError(eid)
    p = json.loads(row["payload"]); dc = p["duploCheck"]; dc["motivoBloqueio"] = f"[Bloqueado por {curador}]: {motivo}"
    c.execute("UPDATE editais SET status='quarantined', quarentena=? WHERE id=?", (db.j(quarantine_row(p, dc)), eid)); c.commit()

def dispatch_alerts(c, edital: dict) -> int:
    n = 0
    for s in c.execute("SELECT * FROM subscribers"):
        sub = dict(s); m = match.score_edital(edital, json.loads(sub["tap"]))
        if m["score"] < sub["min_score"]: continue
        subj, body = notify.compose(sub, edital, m["score"], m["motivos"])
        envio = {"email": notify.send_email(sub["email"], subj, body)}
        canais = ["E-mail"]
        if sub["whatsapp"]:
            envio["whatsapp"] = notify.send_whatsapp(sub["whatsapp"], f"{subj}\n{edital['titulo']}"); canais.append("WhatsApp")
        try:
            c.execute("INSERT INTO alerts(email,edital_id,titulo,orgao,score,motivos,canais,envio,created) VALUES(?,?,?,?,?,?,?,?,?)",
                      (sub["email"], edital["id"], edital["titulo"], edital["orgao"], m["score"], db.j(m["motivos"][:3]), db.j(canais), db.j(envio), now()))
            n += 1
        except Exception: pass          # UNIQUE(email, edital_id): não repete alerta
    c.commit(); return n
