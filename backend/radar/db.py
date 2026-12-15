import json, sqlite3, os, yaml
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
  id TEXT PRIMARY KEY, nome TEXT, esfera TEXT, uf TEXT, aba_monitorada TEXT, url_aba TEXT,
  ativo INTEGER DEFAULT 1, abertos INTEGER DEFAULT 0, ultima_sync TEXT, ultimo_erro TEXT);
-- 'payload' guarda o edital exatamente no formato que o site consome
CREATE TABLE IF NOT EXISTS editais(
  id TEXT PRIMARY KEY, source_id TEXT, url_origem TEXT, status TEXT,   -- pending|published|quarantined|rejected|expired
  payload TEXT, quarentena TEXT, first_seen TEXT, last_seen TEXT, data_limite TEXT);
CREATE TABLE IF NOT EXISTS subscribers(
  email TEXT PRIMARY KEY, nome TEXT, whatsapp TEXT, nome_projeto TEXT, tap TEXT,
  min_score INTEGER DEFAULT 70, token TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT, edital_id TEXT, titulo TEXT, orgao TEXT,
  score INTEGER, motivos TEXT, canais TEXT, envio TEXT, lido INTEGER DEFAULT 0, created TEXT,
  UNIQUE(email, edital_id));
CREATE TABLE IF NOT EXISTS texts(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, resumo TEXT);
"""

def conn():
    c = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c

def init():
    c = conn(); c.executescript(SCHEMA)
    with open(config.SOURCES_FILE, encoding="utf-8") as f:
        for s in yaml.safe_load(f)["sources"]:
            c.execute("""INSERT INTO sources(id,nome,esfera,uf,aba_monitorada,url_aba,ativo)
                         VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                         nome=excluded.nome, esfera=excluded.esfera, uf=excluded.uf,
                         aba_monitorada=excluded.aba_monitorada, url_aba=excluded.url_aba""",
                      (s["id"], s["nome"], s["esfera"], s["uf"], s["aba_monitorada"], s["url_aba"], int(s.get("ativo", True))))
    c.commit(); c.close()

def load_sources_cfg():
    with open(config.SOURCES_FILE, encoding="utf-8") as f:
        return {s["id"]: s for s in yaml.safe_load(f)["sources"]}

def j(v): return json.dumps(v, ensure_ascii=False)
