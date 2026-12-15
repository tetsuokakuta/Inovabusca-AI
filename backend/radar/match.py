"""Mesmo critério de aderência do site (computeTapMatches), em Python."""
def _fmt(v):
    return f"R$ {v/1e6:.1f} mi" if v >= 1e6 else f"R$ {v/1e3:.0f} mil"

def score_edital(e: dict, tap: dict) -> dict:
    score, motivos, lacunas = 20, [], []
    kws = [k.strip().lower() for k in (tap.get("palavrasChave") or "").split(",") if k.strip()]
    full = f"{tap.get('titulo','')} {tap.get('descricao','')} {tap.get('palavrasChave','')}".lower()
    uf = e.get("uf", "Nacional")
    if uf in ("Nacional", tap.get("uf")):
        score += 22; motivos.append("Abrangência Nacional (elegível em qualquer UF)" if uf == "Nacional" else f"Sede compatível com edital estadual ({tap.get('uf')})")
    else:
        score -= 35; lacunas.append(f"Exige sede em {uf}")
    if tap.get("porte") in e.get("portes", []):
        score += 20; motivos.append(f"Porte \"{tap.get('porte')}\" diretamente elegível")
    else:
        score -= 20; lacunas.append("Porte fora do público-alvo")
    orc, mn, tt = tap.get("orcamentoDesejado", 0), e.get("minimoProjeto", 0), e.get("tetoProjeto", 0)
    if tt and mn * 0.8 <= orc <= tt * 1.15:
        score += 18; motivos.append(f"Orçamento ({_fmt(orc)}) alinhado ao teto ({_fmt(tt)})")
    elif tt and orc > tt:
        score += 4; lacunas.append(f"Orçamento supera o teto de {_fmt(tt)}")
    if not e.get("exigeContrapartidaFinanceira"):
        score += 10; motivos.append("Isento de contrapartida financeira direta")
    elif tap.get("aceitaContrapartida"):
        score += 8; motivos.append("Contrapartida compatível")
    else:
        score -= 12; lacunas.append("Exige contrapartida financeira")
    if "obrigatória" in (e.get("parceriaIct") or "").lower():
        if tap.get("possuiParceriaIct"): score += 10; motivos.append("Requisito de parceria com ICT atendido")
        else: score -= 15; lacunas.append("Exige parceria obrigatória com ICT")
    elif tap.get("possuiParceriaIct"):
        score += 5; motivos.append("Parceria com ICT gera pontuação bônus")
    temas = [t for t in e.get("temas", []) if t.lower() in full or any(k in t.lower() or t.lower() in k for k in kws)]
    if temas:
        score += min(20, len(temas) * 8); motivos.append("Aderência temática: " + ", ".join(temas))
    return {"score": max(12, min(99, score)), "motivos": motivos, "lacunas": lacunas}
