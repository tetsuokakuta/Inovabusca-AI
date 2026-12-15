"""Envio de alertas. Sem SMTP_HOST / WHATSAPP_WEBHOOK_URL => modo simulação (apenas registra)."""
import os, smtplib, logging, requests
from email.message import EmailMessage
from . import config

log = logging.getLogger("radar.notify")

def send_email(to: str, subject: str, body: str) -> str:
    host = os.getenv("SMTP_HOST")
    if not host:
        log.info("[SIMULADO] e-mail para %s: %s", to, subject); return "simulado"
    m = EmailMessage(); m["From"] = os.getenv("MAIL_FROM", "alertas@localhost"); m["To"] = to; m["Subject"] = subject
    m.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=30) as s:
            s.starttls()
            if os.getenv("SMTP_USER"): s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASS", ""))
            s.send_message(m)
        return "enviado"
    except Exception as e:
        log.error("falha e-mail %s: %s", to, e); return f"erro: {e}"

def send_whatsapp(number: str, text: str) -> str:
    url = os.getenv("WHATSAPP_WEBHOOK_URL")
    if not url:
        log.info("[SIMULADO] WhatsApp para %s", number); return "simulado"
    try:
        r = requests.post(url, json={"to": number, "text": text}, timeout=20); r.raise_for_status(); return "enviado"
    except Exception as e:
        log.error("falha whatsapp %s: %s", number, e); return f"erro: {e}"

def compose(sub: dict, edital: dict, score: int, motivos: list[str]) -> tuple[str, str]:
    subj = f"Nova oportunidade ({score}% de aderência): {edital['orgao']}"
    body = (f"Olá, {sub['nome']}!\n\nUm novo edital foi publicado pela curadoria e combina com o projeto "
            f"\"{sub['nome_projeto']}\":\n\n{edital['titulo']}\nPrazo: {edital.get('dataLimite','—')}\n\n"
            + "\n".join(f"• {m}" for m in motivos[:4]) + f"\n\nVer no site: {config.SITE_URL}\n")
    return subj, body
