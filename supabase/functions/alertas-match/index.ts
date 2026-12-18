// Alertas de match por e-mail (Resend). Roda todo dia pelo agendador do banco (pg_cron)
// e também pode ser chamada por um administrador logado, com {"teste": true}, para receber um e-mail de exemplo.
import { createClient } from "npm:@supabase/supabase-js@2";

const SITE = "https://inovabusca.com.br";
const REMETENTE = "InovaBusca AI <alertas@inovabusca.com.br>";
const URL_SB = Deno.env.get("SUPABASE_URL")!;
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const RESEND = Deno.env.get("RESEND_API_KEY") || "";

const TAP_VAZIO = { titulo: "", porte: "ME", uf: "RS", orcamentoDesejado: 0, possuiParceriaIct: false, aceitaContrapartida: false, palavrasChave: "", descricao: "" };
const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const prazoBr = (d?: string) => (/^\d{4}-\d{2}-\d{2}$/.test(d || "") ? d!.split("-").reverse().join("/") : d || "fluxo contínuo");
const vigente = (e: any) => e.fluxoContinuo || !e.dataLimite || new Date(`${e.dataLimite}T23:59:59-03:00`) >= new Date();
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });

const TEMAS_ABERTOS = ["todas as áreas", "inovação empresarial", "inovação industrial", "p&d empresarial", "tecnologia e inovação", "pesquisa científica", "startups", "pequenas empresas", "empreendedorismo inovador", "crédito"];

// Mesma conta do "Match a TAP" do site (index.html, computeTapMatches)
function pontuar(edital: any, tap: any) {
  const kw = String(tap.palavrasChave || "").split(",").map((k: string) => k.trim().toLowerCase()).filter(Boolean);
  const texto = `${tap.titulo} ${tap.descricao} ${tap.palavrasChave}`.toLowerCase();
  const portes: string[] = edital.portes || [], temas: string[] = edital.temas || [];
  let s = 20;
  s += edital.uf === "Nacional" || edital.uf === tap.uf ? 22 : -35;
  s += portes.includes(tap.porte) ? 20 : -20;
  const orc = Number(tap.orcamentoDesejado) || 0;
  if (edital.tetoProjeto && orc >= (edital.minimoProjeto || 0) * 0.8 && orc <= edital.tetoProjeto) s += 18;
  else if (edital.tetoProjeto && orc > edital.tetoProjeto && orc <= edital.tetoProjeto * 1.15) s += 10;
  else if (edital.tetoProjeto && orc > edital.tetoProjeto) s += 4;
  if (!edital.exigeContrapartidaFinanceira) s += 10; else s += tap.aceitaContrapartida ? 8 : -12;
  if (String(edital.parceriaIct || "").toLowerCase().includes("obrigatória")) s += tap.possuiParceriaIct ? 10 : -15;
  else if (tap.possuiParceriaIct) s += 5;
  const temasOk = temas.filter((t) => texto.includes(t.toLowerCase()) || kw.some((k) => t.toLowerCase().includes(k) || k.includes(t.toLowerCase())));
  if (temasOk.length) s += Math.min(20, temasOk.length * 8);
  else if (temas.length && !temas.some((t) => TEMAS_ABERTOS.includes(t.toLowerCase()))) s -= 15;
  return { score: Math.max(12, Math.min(99, s)), temas: temasOk };
}

function montarEmail(nome: string, blocos: { projeto: string; itens: any[] }[], teste = false) {
  const total = blocos.reduce((n, b) => n + b.itens.length, 0);
  const assunto = `${teste ? "[Teste] " : ""}${total === 1 ? "1 nova oportunidade" : `${total} novas oportunidades`} para o seu projeto`;
  const lista = blocos.map((b) => `
    <h3 style="margin:24px 0 8px;font-size:15px;color:#0f172a">Projeto: ${esc(b.projeto)}</h3>
    ${b.itens.map((m) => `
      <div style="border:1px solid #e2e8f0;border-radius:12px;padding:12px 14px;margin:0 0 10px">
        <div style="font-size:13px;color:#059669;font-weight:700">${m.score}% de aderência</div>
        <div style="font-size:14px;font-weight:700;color:#0f172a;margin:4px 0">${esc(m.e.titulo)}</div>
        <div style="font-size:12px;color:#475569">${esc(m.e.orgao || "")} · prazo ${esc(prazoBr(m.e.dataLimite))}${m.temas.length ? ` · temas: ${esc(m.temas.join(", "))}` : ""}</div>
        ${m.link ? `<a href="${esc(m.link)}" style="font-size:12px;color:#2563eb">Ver a chamada oficial</a>` : ""}
      </div>`).join("")}`).join("");
  const html = `<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#334155">
    <h2 style="color:#0f172a;margin:0 0 8px">Olá${nome ? `, ${esc(nome.split(" ")[0])}` : ""}!</h2>
    <p style="font-size:14px">Encontramos ${total === 1 ? "uma chamada nova que combina" : "chamadas novas que combinam"} com o seu projeto no Match a TAP.</p>
    ${lista}
    <p style="font-size:14px"><a href="${SITE}" style="background:#059669;color:#fff;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:700;display:inline-block">Abrir o InovaBusca AI</a></p>
    <p style="font-size:11px;color:#94a3b8;margin-top:24px">Você recebe este aviso porque ligou o alerta de oportunidades em um projeto no InovaBusca AI. Para parar, entre em ${SITE}, abra Minha conta e desmarque o alerta do projeto. Confira sempre as regras no edital oficial.</p>
  </div>`;
  const text = `Olá! Novas oportunidades para o seu projeto:\n\n` + blocos.map((b) => `Projeto: ${b.projeto}\n` + b.itens.map((m) => `- ${m.score}% · ${m.e.titulo} · prazo ${prazoBr(m.e.dataLimite)}${m.link ? `\n  ${m.link}` : ""}`).join("\n")).join("\n\n") + `\n\nAbrir: ${SITE}\nPara parar de receber, desmarque o alerta do projeto em Minha conta.`;
  return { assunto, html, text };
}

async function enviar(para: string, m: { assunto: string; html: string; text: string }) {
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${RESEND}`, "Content-Type": "application/json" },
    body: JSON.stringify({ from: REMETENTE, to: [para], subject: m.assunto, html: m.html, text: m.text }),
  });
  if (!r.ok) throw new Error(`Resend ${r.status}: ${(await r.text()).slice(0, 200)}`);
  return (await r.json()).id;
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return json({ erro: "use POST" }, 405);
  if (!RESEND) return json({ erro: "falta o segredo RESEND_API_KEY" }, 500);
  const sb = createClient(URL_SB, SERVICE, { auth: { persistSession: false } });
  const body = await req.json().catch(() => ({}));

  // Quem pode chamar: o agendador (senha interna) ou um administrador logado
  const token = req.headers.get("x-alertas-token") || "";
  let admin: string | null = null;
  if (token) {
    const { data } = await sb.rpc("alertas_token_ok", { t: token });
    if (!data) return json({ erro: "não autorizado" }, 401);
  } else {
    const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
    const { data: u } = await sb.auth.getUser(jwt);
    if (!u?.user) return json({ erro: "não autorizado" }, 401);
    const { data: adm } = await sb.from("administradores").select("email").eq("id", u.user.id).maybeSingle();
    if (!adm) return json({ erro: "só administradores" }, 403);
    admin = adm.email;
  }

  const para = body.para || admin;
  if (body.teste) {
    if (!para) return json({ erro: "informe 'para'" }, 400);
    const exemplo = { e: { titulo: "Chamada de exemplo — Inovação em Energia (teste)", orgao: "Exemplo", dataLimite: "2027-03-31" }, score: 88, temas: ["energia"], link: SITE };
    const id = await enviar(para, montarEmail("", [{ projeto: "Projeto de teste", itens: [exemplo] }], true));
    return json({ teste: true, enviadoPara: para, id });
  }

  const { data: cur } = await sb.from("curadoria_editais").select("edital_id,payload").eq("decisao", "publicado");
  const editais = (cur || []).map((c: any) => ({ ...c.payload, id: c.payload?.id || c.edital_id }))
    .filter((e: any) => e.duploCheck?.aprovado && vigente(e));
  const { data: projetos } = await sb.from("projetos").select("id,user_id,titulo,tap,min_score,editais_vistos,editais_avisados").eq("alerta_ativo", true);
  const porUsuario = new Map<string, { projeto: any; itens: any[] }[]>();
  for (const p of projetos || []) {
    const tap = { ...TAP_VAZIO, ...(p.tap || {}) };
    const ja = new Set([...(p.editais_vistos || []), ...(p.editais_avisados || [])]);
    const itens = editais.filter((e: any) => !ja.has(e.id))
      .map((e: any) => ({ e, ...pontuar(e, tap), link: e.duploCheck?.abaOficialUrl || e.linkPortal || e.linkPdf || e.url_origem }))
      .filter((m: any) => m.score >= (p.min_score ?? 70)).sort((a: any, b: any) => b.score - a.score).slice(0, 5);
    if (itens.length) porUsuario.set(p.user_id, [...(porUsuario.get(p.user_id) || []), { projeto: p, itens }]);
  }

  const resultado: any[] = [];
  for (const [uid, blocos] of porUsuario) {
    const { data: u } = await sb.from("usuarios").select("email,nome").eq("id", uid).maybeSingle();
    if (!u?.email) continue;
    try {
      const id = await enviar(u.email, montarEmail(u.nome, blocos.map((b) => ({ projeto: b.projeto.titulo, itens: b.itens }))));
      for (const b of blocos) {
        await sb.from("projetos").update({ editais_avisados: [...(b.projeto.editais_avisados || []), ...b.itens.map((m: any) => m.e.id)] }).eq("id", b.projeto.id);
      }
      resultado.push({ usuario: uid, oportunidades: blocos.reduce((n, b) => n + b.itens.length, 0), id });
    } catch (err) {
      resultado.push({ usuario: uid, erro: String(err) });
    }
  }
  return json({ editaisPublicados: editais.length, projetosComAlerta: projetos?.length || 0, emails: resultado });
});
