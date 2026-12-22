// Parceiros estratégicos: a partir de uma proposta salva ou de um tema, identifica universidades, ICTs,
// empresas e pesquisadores que já publicam sobre o que o projeto precisa (dados do OpenAlex, com os trabalhos
// como evidência) e indica tipos de fornecedor a procurar. A IA só avalia candidatos encontrados, nunca inventa nomes.
// Terceira ferramenta da versão paga: gasta 1 crédito (administrador não gasta). Ainda não ligada ao site.
import { createClient } from "npm:@supabase/supabase-js@2";
import { buscarParceiros, textoBase } from "./parceiros.ts";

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
  const desde = Math.min(anoAtual, Math.max(1990, Number(body.desde) || anoAtual - 8));
  const brasil = body.abrangencia !== "mundo";
  const uf = String(body.uf || p?.dados?.uf || "").toUpperCase().slice(0, 2) || null;
  const ref = `parceiros:${dono}:${Date.now()}`;
  const cobra = !admin;
  if (cobra) {
    const { data: ok } = await sb.rpc("gastar_credito", { p_user: dono, p_ref: ref, p_motivo: "busca de parceiros" });
    if (!ok) return json({ erro: "sem créditos", precisa_creditos: true }, 402);
  }
  try {
    const r = await buscarParceiros(textoBase(p, tema, body.edital || null), { desde, brasil, uf });
    if (r.vazio) {
      if (cobra) await sb.rpc("devolver_credito", { p_user: dono, p_ref: ref, p_motivo: "busca de parceiros" });
      return json({ ...r, aviso: "Nenhum grupo de pesquisa encontrado para este tema. O crédito foi devolvido; tente descrever o projeto com outras palavras." });
    }
    const resultado = { ...r, desde, abrangencia: brasil ? "brasil" : "mundo", uf,
      aviso: "Candidatos encontrados pelas publicações no OpenAlex e avaliados por IA. Empresas que não publicam artigos não aparecem; por isso os fornecedores vêm como tipos a procurar. Confirme interesse e capacidade de cada parceiro antes de citá-lo na proposta." };
    const { data: salvo, error } = await sb.from("parceiros_buscas").insert({
      user_id: dono, proposta_id: p?.id || null, tema: p ? p.titulo : tema.slice(0, 4000),
      total_candidatos: (r.instituicoes?.length || 0) + (r.empresas?.length || 0) + (r.pesquisadores?.length || 0), resultado,
    }).select("id, criado_em").single();
    if (error) throw error;
    return json({ id: salvo.id, criado_em: salvo.criado_em, ...resultado });
  } catch (err) {
    if (cobra) await sb.rpc("devolver_credito", { p_user: dono, p_ref: ref, p_motivo: "busca de parceiros" });
    return json({ erro: "falha na busca de parceiros", detalhe: String(err).slice(0, 300) }, 500);
  }
});
