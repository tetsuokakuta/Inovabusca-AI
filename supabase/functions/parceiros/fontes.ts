// Coleta de candidatos a parceiro no OpenAlex: instituições (universidades, ICTs, empresas, hospitais, órgãos)
// e pesquisadores que publicaram sobre o tema do projeto. Nome, cidade, tipo e evidências vêm só do OpenAlex.

type Fetcher = typeof fetch;
const UA = { "User-Agent": "InovaBuscaBot/1.0 (+https://inovabusca.com.br)" };
const mailto = () => { try { return Deno.env.get("OPENALEX_MAILTO") || ""; } catch { return ""; } };
const curto = (id: string) => String(id || "").replace("https://openalex.org/", "");

export const TIPOS: Record<string, string> = {
  education: "Universidade / instituto de ensino", facility: "Instituto de pesquisa (ICT)", government: "Órgão público de pesquisa",
  company: "Empresa", healthcare: "Hospital / instituição de saúde", nonprofit: "Organização sem fins lucrativos",
  archive: "Acervo / museu", funder: "Agência de fomento", other: "Outra",
};

export type Evidencia = { titulo: string; ano: number | null; link: string | null };
export type Instituicao = { cod: string; openalex: string; nome: string; tipo: string; tipo_rotulo: string; pais: string | null;
  cidade: string | null; estado: string | null; ror: string | null; site: string | null; artigos: number; citacoes: number; evidencias: Evidencia[] };
export type Pesquisador = { cod: string; openalex: string; nome: string; orcid: string | null; instituicao: string | null; instituicao_cod: string | null;
  artigos: number; citacoes: number; evidencias: Evidencia[] };

export async function buscarTrabalhos(consulta: string, o: { desde: number; brasil: boolean; porConsulta?: number; fetcher?: Fetcher }) {
  const u = new URL("https://api.openalex.org/works");
  u.searchParams.set("search", consulta.slice(0, 300));
  const f = ["is_retracted:false", `from_publication_date:${o.desde}-01-01`];
  if (o.brasil) f.push("authorships.institutions.country_code:BR");
  u.searchParams.set("filter", f.join(","));
  u.searchParams.set("per-page", String(o.porConsulta ?? 50));
  u.searchParams.set("select", "id,doi,title,publication_year,cited_by_count,authorships");
  if (mailto()) u.searchParams.set("mailto", mailto());
  const r = await (o.fetcher || fetch)(u.toString(), { headers: UA });
  if (!r.ok) throw new Error(`OpenAlex ${r.status}`);
  return ((await r.json()).results || []) as any[];
}

// Soma, por instituição e por pesquisador, quantos trabalhos do tema cada um tem (sem repetir trabalho).
export function agregar(trabalhos: any[], o: { brasil: boolean; maxInst?: number; maxPesq?: number }) {
  const vistos = new Set<string>();
  const inst = new Map<string, any>(), pesq = new Map<string, any>();
  for (const w of trabalhos) {
    if (!w?.id || vistos.has(w.id)) continue;
    vistos.add(w.id);
    const doi = w.doi ? String(w.doi).replace(/^https?:\/\/doi\.org\//i, "") : null;
    const ev: Evidencia = { titulo: String(w.title || "").trim(), ano: w.publication_year ?? null, link: doi ? `https://doi.org/${doi}` : w.id };
    if (!ev.titulo) continue;
    const cit = Number(w.cited_by_count) || 0;
    const instDoTrabalho = new Set<string>();
    for (const a of w.authorships || []) {
      const insts = (a.institutions || []).filter((i: any) => i?.id && (!o.brasil || i.country_code === "BR"));
      for (const i of insts) {
        if (instDoTrabalho.has(i.id)) continue;
        instDoTrabalho.add(i.id);
        const x = inst.get(i.id) || { openalex: curto(i.id), nome: i.display_name, tipo: i.type || "other", pais: i.country_code || null, ror: i.ror || null, artigos: 0, citacoes: 0, evidencias: [] };
        x.artigos++; x.citacoes += cit; if (x.evidencias.length < 3) x.evidencias.push(ev);
        inst.set(i.id, x);
      }
      const au = a.author;
      if (au?.id && insts.length) {
        const y = pesq.get(au.id) || { openalex: curto(au.id), nome: au.display_name, orcid: au.orcid || null, inst_id: insts[0].id, instituicao: insts[0].display_name, artigos: 0, citacoes: 0, evidencias: [] };
        y.artigos++; y.citacoes += cit; if (y.evidencias.length < 3) y.evidencias.push(ev);
        pesq.set(au.id, y);
      }
    }
  }
  const ordem = (a: any, b: any) => b.artigos - a.artigos || b.citacoes - a.citacoes;
  const instituicoes = [...inst.values()].sort(ordem).slice(0, o.maxInst ?? 20);
  const pesquisadores = [...pesq.values()].filter((p) => p.artigos >= 2 || pesq.size < 15).sort(ordem).slice(0, o.maxPesq ?? 15);
  return { instituicoes, pesquisadores, total_trabalhos: vistos.size };
}

// Completa cidade, estado e site das instituições (uma chamada para até 50).
export async function detalharInstituicoes(ids: string[], fetcher?: Fetcher) {
  if (!ids.length) return new Map<string, any>();
  const u = new URL("https://api.openalex.org/institutions");
  u.searchParams.set("filter", `openalex:${ids.slice(0, 50).join("|")}`);
  u.searchParams.set("per-page", "50");
  u.searchParams.set("select", "id,geo,homepage_url,ror");
  if (mailto()) u.searchParams.set("mailto", mailto());
  const r = await (fetcher || fetch)(u.toString(), { headers: UA });
  if (!r.ok) return new Map<string, any>(); // detalhe é opcional; não derruba a busca
  return new Map<string, any>(((await r.json()).results || []).map((i: any) => [curto(i.id), i]));
}

export function montarCandidatos(ag: ReturnType<typeof agregar>, det: Map<string, any>) {
  const instituicoes: Instituicao[] = ag.instituicoes.map((x: any, k: number) => {
    const d = det.get(x.openalex) || {};
    return { cod: `I${k + 1}`, openalex: x.openalex, nome: x.nome, tipo: x.tipo, tipo_rotulo: TIPOS[x.tipo] || TIPOS.other, pais: x.pais,
      cidade: d.geo?.city || null, estado: d.geo?.region || null, ror: x.ror || d.ror || null, site: d.homepage_url || null,
      artigos: x.artigos, citacoes: x.citacoes, evidencias: x.evidencias };
  });
  const codInst = new Map(ag.instituicoes.map((x: any, k: number) => [x.openalex, `I${k + 1}`]));
  const pesquisadores: Pesquisador[] = ag.pesquisadores.map((y: any, k: number) => ({
    cod: `P${k + 1}`, openalex: y.openalex, nome: y.nome, orcid: y.orcid, instituicao: y.instituicao,
    instituicao_cod: codInst.get(curto(y.inst_id)) || null, artigos: y.artigos, citacoes: y.citacoes, evidencias: y.evidencias,
  }));
  return { instituicoes, pesquisadores };
}

// Sigla do estado a partir do nome devolvido pelo OpenAlex (ex.: "São Paulo" -> "SP").
const UFS: Record<string, string> = { acre: "AC", alagoas: "AL", amapa: "AP", amazonas: "AM", bahia: "BA", ceara: "CE", "distrito federal": "DF",
  "espirito santo": "ES", goias: "GO", maranhao: "MA", "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG", para: "PA",
  paraiba: "PB", parana: "PR", pernambuco: "PE", piaui: "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN", "rio grande do sul": "RS",
  rondonia: "RO", roraima: "RR", "santa catarina": "SC", "sao paulo": "SP", sergipe: "SE", tocantins: "TO" };
export function siglaUF(estado: string | null) {
  if (!estado) return null;
  return UFS[estado.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()] || null;
}
