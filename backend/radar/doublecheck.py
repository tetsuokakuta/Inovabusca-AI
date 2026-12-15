"""Duplo check automático: (1) está na aba oficial de abertos? (2) a vigência no PDF ainda vale?"""
import datetime as dt, hashlib, re

def run(item, fields: dict, aba_nome: str, aba_url: str, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    enc = re.search(r"encerrad|prorrogad[oa] at[eé] \d|suspens", item.contexto, re.I)
    c1 = not enc
    d = fields.get("deadline")
    if d is None and fields.get("fluxo_continuo"):
        c2, s2 = True, "Vigência validada: fluxo contínuo, sem data limite (confirmar na curadoria)"
    elif d is None:
        c2, s2 = False, "Vigência não identificada no PDF (revisão manual)" if fields.get("texto_ok") else "PDF ausente ou ilegível"
    elif d < today:
        c2, s2 = False, f"Prazo vencido em {d.strftime('%d/%m/%Y')}"
    else:
        c2, s2 = True, f"Vigência validada no PDF (submissão até {d.strftime('%d/%m/%Y')})"
    s1 = f'Confirmado na aba "{aba_nome}"' if c1 else "Listagem indica edital encerrado/suspenso"
    motivo = None if (c1 and c2) else (s1 if not c1 else s2)
    h = hashlib.sha256((item.url_pagina + (item.url_pdf or "") + str(d)).encode()).hexdigest()[:8]
    return {"aprovado": c1 and c2, "abaOficialUrl": aba_url, "abaNome": aba_nome,
            "check1AbaAbertos": s1, "check2VigenciaPdf": s2,
            "dataCheck": dt.datetime.now().strftime("Hoje, %H:%M"), "hashVerificacao": f"SHA256:{h}",
            "motivoBloqueio": motivo}
