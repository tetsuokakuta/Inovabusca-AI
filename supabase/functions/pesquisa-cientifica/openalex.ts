// Busca de artigos no OpenAlex (base aberta e gratuita, cobre todas as áreas e inclui SciELO).
// Os dados de cada artigo vêm só do OpenAlex; a IA nunca escreve título, autor, ano ou DOI.

export type Artigo = {
  n: number; id: string; titulo: string; ano: number | null; autores: string[]; veiculo: string | null;
  doi: string | null; link: string | null; acesso_aberto: boolean; citacoes: number; resumo: string; tipo: string | null;
};

const CAMPOS = "id,doi,title,display_name,publication_year,authorships,primary_location,open_access,cited_by_count,abstract_inverted_index,type";

// O OpenAlex guarda o resumo como índice invertido (palavra -> posições); aqui ele volta a ser texto.
export function resumoDoIndice(idx: Record<string, number[]> | null | undefined, limite = 1200): string {
  if (!idx) return "";
  const pos: string[] = [];
  for (const [palavra, lista] of Object.entries(idx)) for (const i of lista) pos[i] = palavra;
  const txt = pos.filter(Boolean).join(" ");
  return txt.length > limite ? txt.slice(0, limite) + "…" : txt;
}

export function normalizar(w: any): Omit<Artigo, "n"> {
  const loc = w.primary_location || {};
  const doi = w.doi ? String(w.doi).replace(/^https?:\/\/doi\.org\//i, "") : null;
  return {
    id: String(w.id || ""),
    titulo: String(w.title || w.display_name || "").trim(),
    ano: w.publication_year ?? null,
    autores: (w.authorships || []).map((a: any) => a?.author?.display_name).filter(Boolean).slice(0, 10),
    veiculo: loc?.source?.display_name || null,
    doi,
    link: doi ? `https://doi.org/${doi}` : (w.open_access?.oa_url || loc?.landing_page_url || w.id || null),
    acesso_aberto: !!w.open_access?.is_oa,
    citacoes: Number(w.cited_by_count) || 0,
    resumo: resumoDoIndice(w.abstract_inverted_index),
    tipo: w.type || null,
  };
}

export async function buscarOpenAlex(consulta: string, opts: { desde?: number; porConsulta?: number; fetcher?: typeof fetch } = {}) {
  const f = opts.fetcher || fetch;
  const u = new URL("https://api.openalex.org/works");
  u.searchParams.set("search", consulta.slice(0, 300));
  const filtros = ["is_retracted:false", "type:article|review|preprint|book-chapter|dissertation"];
  if (opts.desde) filtros.push(`from_publication_date:${opts.desde}-01-01`);
  u.searchParams.set("filter", filtros.join(","));
  u.searchParams.set("per-page", String(opts.porConsulta ?? 15));
  u.searchParams.set("select", CAMPOS);
  let mail = ""; try { mail = Deno.env.get("OPENALEX_MAILTO") || ""; } catch { /* fora do Deno (página de teste) */ }
  if (mail) u.searchParams.set("mailto", mail);
  const r = await f(u.toString(), { headers: { "User-Agent": "InovaBuscaBot/1.0 (+https://inovabusca.com.br)" } });
  if (!r.ok) throw new Error(`OpenAlex ${r.status}`);
  const j = await r.json();
  return (j.results || []).map(normalizar).filter((a: any) => a.titulo);
}

// Junta os resultados das consultas, tira repetidos (DOI ou título) e prioriza quem aparece em mais consultas.
export function juntar(listas: Omit<Artigo, "n">[][], maximo = 25): Artigo[] {
  const mapa = new Map<string, { a: Omit<Artigo, "n">; vezes: number; melhor: number }>();
  const chave = (a: Omit<Artigo, "n">) => (a.doi || a.titulo).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");
  listas.forEach((lista) => lista.forEach((a, pos) => {
    const k = chave(a); const atual = mapa.get(k);
    if (atual) { atual.vezes++; atual.melhor = Math.min(atual.melhor, pos); }
    else mapa.set(k, { a, vezes: 1, melhor: pos });
  }));
  return [...mapa.values()]
    .sort((x, y) => y.vezes - x.vezes || x.melhor - y.melhor || y.a.citacoes - x.a.citacoes)
    .slice(0, maximo)
    .map((v, i) => ({ n: i + 1, ...v.a }));
}

// Referência no estilo ABNT montada só com os metadados (sem IA).
export function abnt(a: Artigo): string {
  const nomes = a.autores.slice(0, 3).map((nome) => {
    const partes = nome.trim().split(/\s+/);
    if (partes.length < 2) return nome.toUpperCase();
    const sobrenome = partes.pop()!.toUpperCase();
    return `${sobrenome}, ${partes.map((p) => p[0].toUpperCase() + ".").join(" ")}`;
  });
  const autores = nomes.length ? nomes.join("; ") + (a.autores.length > 3 ? " et al." : "") : "AUTORIA NÃO INFORMADA";
  const partes = [`${autores.replace(/\.$/, "")}. ${a.titulo.replace(/\.$/, "")}.`];
  if (a.veiculo) partes.push(`${a.veiculo},`);
  if (a.ano) partes.push(`${a.ano}.`);
  if (a.doi) partes.push(`DOI: ${a.doi}.`);
  else if (a.link) partes.push(`Disponível em: ${a.link}.`);
  return partes.join(" ");
}
