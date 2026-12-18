"""Modo "robô sem servidor": o estado fica num JSON do repositório, lido pelo site.

Cada execução (GitHub Actions, todo dia) carrega o JSON num SQLite temporário,
roda o pipeline normal e grava o JSON de volta. A publicação no site é decidida
pela curadoria (tabela curadoria_editais no Supabase), não aqui.
"""
import datetime as dt, json, logging, os, socket
from . import db, pipeline

GUARDA_EXPIRADOS_DIAS = 60
MAX_EXECUCOES = 30


def carregar(c, caminho: str) -> None:
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    for e in d.get("editais", []):
        c.execute("INSERT OR REPLACE INTO editais VALUES(?,?,?,?,?,?,?,?,?)",
                  (e["id"], e["source_id"], e["url_origem"], e["status"], db.j(e["payload"]),
                   db.j(e["quarentena"]) if e.get("quarentena") else None,
                   e["first_seen"], e["last_seen"], e.get("data_limite", "")))
    for s in d.get("fontes", []):
        c.execute("UPDATE sources SET ultima_sync=?, ultimo_erro=? WHERE id=?",
                  (s.get("ultima_sync"), s.get("ultimo_erro"), s["id"]))
    for r in reversed(d.get("execucoes", [])):
        c.execute("INSERT INTO runs(started,finished,resumo) VALUES(?,?,?)",
                  (r["inicio"], r["fim"], db.j(r["resumo"])))
    c.commit()


def exportar(c, caminho: str) -> dict:
    limite = (dt.date.today() - dt.timedelta(days=GUARDA_EXPIRADOS_DIAS)).isoformat()
    editais = []
    for r in c.execute("SELECT * FROM editais ORDER BY first_seen DESC, id"):
        if r["status"] == "expired" and (r["data_limite"] or "") < limite:
            continue
        editais.append({"id": r["id"], "source_id": r["source_id"], "url_origem": r["url_origem"],
                        "status": r["status"], "payload": json.loads(r["payload"]),
                        "quarentena": json.loads(r["quarentena"]) if r["quarentena"] else None,
                        "first_seen": r["first_seen"], "last_seen": r["last_seen"],
                        "data_limite": r["data_limite"] or ""})
    fontes = [{"id": r["id"], "nome": r["nome"], "ativo": bool(r["ativo"]), "ultima_sync": r["ultima_sync"],
               "ultimo_erro": r["ultimo_erro"]}
              for r in c.execute("SELECT * FROM sources ORDER BY id")]
    execucoes = [{"inicio": r["started"], "fim": r["finished"], "resumo": json.loads(r["resumo"])}
                 for r in c.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (MAX_EXECUCOES,))]
    saida = {"atualizadoEm": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "execucoes": execucoes, "fontes": fontes, "editais": editais}
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)
    return saida


def rodar(caminho: str, only: list[str] | None = None) -> dict:
    socket.setdefaulttimeout(40)        # nenhum site lento trava o robô (inclui robots.txt)
    db.init()
    c = db.conn(); carregar(c, caminho); c.close()
    try:
        resumo = pipeline.run_all(only)
    except KeyboardInterrupt:           # tempo esgotado (timeout -s INT): salva o que já coletou
        logging.getLogger("radar").warning("tempo esgotado: salvando as fontes já visitadas")
        resumo = {"interrompido": True}
    c = db.conn(); saida = exportar(c, caminho); c.close()
    st = {}
    for e in saida["editais"]:
        st[e["status"]] = st.get(e["status"], 0) + 1
    return {"fontes": resumo, "situacao": st}
