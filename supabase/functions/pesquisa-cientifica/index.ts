// Pesquisa científica (estado da arte): a partir de uma proposta salva ou de um tema, busca artigos
// no OpenAlex e devolve um panorama da literatura, os trabalhos mais próximos, lacunas, grau de novidade
// e um rascunho para a seção "Problema e estado da arte", sempre citando só artigos encontrados.
// Segunda ferramenta da versão paga: gasta 1 crédito (administrador não gasta). Ainda não ligada ao site.
import { createClient } from "npm:@supabase/supabase-js@2";
import { pesquisar, textoBase } from "./pesquisa.ts";

const URL_SB = Deno.env.get("SUPABASE_URL")!;
const SERVICE = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const CORS = { "Access-Control-Allow-Origin": "https://inovabusca.com.br", "Access-Control-Allow-Headers": "authorization, content-type, x-alertas-token", "Access-Control-Allow-Methods": "POST, OPTIONS" };
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { ...CORS, "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
  if (req.method !== "POST") return json({ erro: "use POST" }, 405);
  const sb = createClient(URL_SB, SERVICE, { auth: { persistSession: false } });
  const body = await req.json().catch(() => ({}));
  const tema = String(body.tema || "").trim();
  if (!body.proposta_id && (tema.length < 30 || tema.length > 4000)) return json({ erro: "informe proposta_id ou um tema de 30 a 4.000 caracteres" }, 400);

  // Quem chama: usuário logado ou o teste interno (senha do Vault)
  let uid: string | null = null, admin = false;
  const token = req.headers.get("x-alertas-token") || "";
  if (token) {
    const { data } = await sb.rpc("alertas_token_ok", { t: token });
    if (!data) return json({ erro: "não autorizado" }, 401);
    admin = true;
  } else {
    const jwt = (req.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
    const { data: u } = await sb.auth.getUser(jwt);
    if (!u?.user) return json({ erro: "entre na sua conta" }, 401);
    uid = u.user.id;
    const { data: adm } = await sb.from("administradores").select("id").eq("id", uid).maybeSingle();
    admin = !!adm;
  }

  let p: any = null;
  if (body.proposta_id) {
    const { data } = await sb.from("propostas").select("*").eq("id", body.proposta_id).maybeSingle();
    if (!data || (!admin && data.user_id !== uid)) return json({ erro: "proposta não encontrada" }, 404);
    p = data;
  }
  const dono = p?.user_id || uid;
  if (!dono) return json({ erro: "informe proposta_id no teste interno" }, 400);

  const anoAtual = new Date().getFullYear();
  const desde = Math.min(anoAtual, Math.max(1990, Number(body.desde) || anoAtual - 10));
  const ref = `pesquisa:${dono}:${Date.now()}`;
  const cobra = !admin;
  if (cobra) {
    const { data: ok } = await sb.rpc("gastar_credito", { p_user: dono, p_ref: ref, p_motivo: "pesquisa científica" });
    if (!ok) return json({ erro: "sem créditos", precisa_creditos: true }, 402);
  }
  try {
    const r = await pesquisar(textoBase(p, tema, body.edital || null), { desde });
    if (r.vazio) {
      if (cobra) await sb.rpc("devolver_credito", { p_user: dono, p_ref: ref, p_motivo: "pesquisa científica" });
      return json({ ...r, aviso: "Nenhum artigo encontrado para este tema. O crédito foi devolvido; tente descrever o projeto com outras palavras." });
    }
    const resultado = { ...r, desde,
      aviso: "Panorama feito por IA a partir dos artigos encontrados no OpenAlex. Leia os artigos citados antes de usar o texto na proposta; a busca não cobre toda a literatura." };
    const { data: salvo, error } = await sb.from("pesquisas_cientificas").insert({
      user_id: dono, proposta_id: p?.id || null, tema: p ? p.titulo : tema.slice(0, 4000),
      total_artigos: r.artigos.length, novidade: r.sintese?.novidade.grau || null, resultado,
    }).select("id, criado_em").single();
    if (error) throw error;
    return json({ id: salvo.id, criado_em: salvo.criado_em, ...resultado });
  } catch (err) {
    if (cobra) await sb.rpc("devolver_credito", { p_user: dono, p_ref: ref, p_motivo: "pesquisa científica" });
    return json({ erro: "falha na pesquisa científica", detalhe: String(err).slice(0, 300) }, 500);
  }
});
