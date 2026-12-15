import json, hmac, os, secrets, datetime as dt, logging
from fastapi import FastAPI, Depends, HTTPException, Header, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from . import config, db, pipeline

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="InovaBusca Radar")
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def _start():
    db.init()
    if os.getenv("RADAR_SCHEDULER") == "1":
        from apscheduler.schedulers.background import BackgroundScheduler
        s = BackgroundScheduler(timezone="America/Sao_Paulo")
        s.add_job(pipeline.run_all, "cron", hour=int(os.getenv("RADAR_CRON_HOUR", 5)), minute=int(os.getenv("RADAR_CRON_MINUTE", 30)))
        s.start()

def admin(authorization: str = Header(default="")):
    tok = authorization.removeprefix("Bearer ").strip()
    if not config.ADMIN_TOKEN or not hmac.compare_digest(tok, config.ADMIN_TOKEN):
        raise HTTPException(401, "não autorizado")

def _rows(q, args=()):
    c = db.conn(); r = [dict(x) for x in c.execute(q, args)]; c.close(); return r

# ---------------- público ----------------
@app.get("/api/public")
def public():
    today = dt.date.today(); eds = []
    for r in _rows("SELECT payload FROM editais WHERE status='published'"):
        p = json.loads(r["payload"])
        if p.get("dataLimite"): p["diasRestantes"] = (dt.date.fromisoformat(p["dataLimite"]) - today).days
        eds.append(p)
    srcs = [{"id": s["id"], "nome": s["nome"], "esfera": s["esfera"], "uf": s["uf"], "abaMonitorada": s["aba_monitorada"],
             "urlAba": s["url_aba"], "ativo": bool(s["ativo"]), "editaisAbertos": s["abertos"], "ultimaSincronizacao": s["ultima_sync"] or "nunca"}
            for s in _rows("SELECT * FROM sources")]
    return {"editais": eds, "connectors": srcs, "texts": {r["key"]: r["value"] for r in _rows("SELECT * FROM texts")}}

class SubIn(BaseModel):
    nome: str; email: str; whatsapp: str = ""; nomeProjeto: str = ""; tap: dict; minScore: int = 70

@app.post("/api/subscribers")
def subscribe(s: SubIn):
    email = s.email.strip().lower(); c = db.conn()
    old = c.execute("SELECT token FROM subscribers WHERE email=?", (email,)).fetchone()
    tok = old["token"] if old else secrets.token_urlsafe(24)
    c.execute("INSERT OR REPLACE INTO subscribers VALUES(?,?,?,?,?,?,?,?)",
              (email, s.nome, s.whatsapp, s.nomeProjeto, db.j(s.tap), s.minScore, tok, pipeline.now())); c.commit(); c.close()
    return {"email": email, "token": tok}

def _owner(email: str, token: str):
    r = _rows("SELECT token FROM subscribers WHERE email=?", (email.lower(),))
    if not r or not hmac.compare_digest(r[0]["token"], token): raise HTTPException(401, "token inválido")

@app.get("/api/alerts")
def my_alerts(email: str, token: str):
    _owner(email, token)
    return [{**a, "motivos": json.loads(a["motivos"]), "canais": json.loads(a["canais"]), "lido": bool(a["lido"]), "criadoEm": a["created"], "editalId": a["edital_id"]}
            for a in _rows("SELECT * FROM alerts WHERE email=? ORDER BY id DESC", (email.lower(),))]

@app.post("/api/alerts/{aid}/read")
def read_alert(aid: int, email: str, token: str):
    _owner(email, token); c = db.conn(); c.execute("UPDATE alerts SET lido=1 WHERE id=? AND email=?", (aid, email.lower())); c.commit(); c.close(); return {"ok": True}

class MinIn(BaseModel): minScore: int
@app.patch("/api/subscribers/me")
def set_min(b: MinIn, email: str, token: str):
    _owner(email, token); c = db.conn(); c.execute("UPDATE subscribers SET min_score=? WHERE email=?", (b.minScore, email.lower())); c.commit(); c.close(); return {"ok": True}

@app.delete("/api/subscribers/me")
def unsubscribe(email: str, token: str):
    _owner(email, token); c = db.conn(); c.execute("DELETE FROM subscribers WHERE email=?", (email.lower(),)); c.commit(); c.close(); return {"ok": True}

# ---------------- administrador ----------------
@app.get("/api/admin/overview", dependencies=[Depends(admin)])
def overview():
    pend = [json.loads(r["payload"]) for r in _rows("SELECT payload FROM editais WHERE status='pending' ORDER BY first_seen DESC")]
    quar = [json.loads(r["quarentena"]) for r in _rows("SELECT quarentena FROM editais WHERE status='quarantined' AND quarentena IS NOT NULL ORDER BY first_seen DESC")]
    subs = [{"id": s["email"], "nome": s["nome"], "email": s["email"], "whatsapp": s["whatsapp"], "nomeProjeto": s["nome_projeto"], "minScore": s["min_score"], "criadoEm": s["created"]} for s in _rows("SELECT * FROM subscribers")]
    als = [{**a, "nome": a["email"], "motivos": json.loads(a["motivos"]), "canais": json.loads(a["canais"]), "lido": bool(a["lido"]), "criadoEm": a["created"]} for a in _rows("SELECT * FROM alerts ORDER BY id DESC LIMIT 200")]
    return {"pending": pend, "quarantine": quar, "subscribers": subs, "alerts": als, "runs": _rows("SELECT * FROM runs ORDER BY id DESC LIMIT 10")}

class ApproveIn(BaseModel): parecer: str = ""; curador: str = "Curadoria"; overrides: dict = {}
class RejectIn(BaseModel): motivo: str = "Retido pela curadoria."; curador: str = "Curadoria"

@app.post("/api/admin/pending/{eid}/approve", dependencies=[Depends(admin)])
def approve(eid: str, b: ApproveIn):
    c = db.conn()
    try: return pipeline.approve(c, eid, b.parecer, b.curador, b.overrides)
    except KeyError: raise HTTPException(404, "edital não está pendente")
    finally: c.close()

@app.post("/api/admin/pending/{eid}/reject", dependencies=[Depends(admin)])
def reject(eid: str, b: RejectIn):
    c = db.conn()
    try: pipeline.reject(c, eid, b.motivo, b.curador); return {"ok": True}
    except KeyError: raise HTTPException(404, "edital não está pendente")
    finally: c.close()

@app.post("/api/admin/run", dependencies=[Depends(admin)])
def run_now(bg: BackgroundTasks): bg.add_task(pipeline.run_all); return {"started": True}

@app.put("/api/admin/texts", dependencies=[Depends(admin)])
def put_texts(t: dict):
    c = db.conn()
    for k, v in t.items(): c.execute("INSERT OR REPLACE INTO texts VALUES(?,?)", (k, str(v)))
    c.commit(); c.close(); return {"ok": True}

class SrcIn(BaseModel): ativo: bool
@app.patch("/api/admin/sources/{sid}", dependencies=[Depends(admin)])
def toggle_source(sid: str, b: SrcIn):
    c = db.conn(); c.execute("UPDATE sources SET ativo=? WHERE id=?", (int(b.ativo), sid)); c.commit(); c.close(); return {"ok": True}
