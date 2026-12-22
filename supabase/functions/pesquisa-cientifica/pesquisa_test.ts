// Testes sem rede: OpenAlex e IA simulados. Rodar com: deno test supabase/functions/pesquisa-cientifica/
function assert(c: unknown, msg = "falhou"): asserts c { if (!c) throw new Error(msg); }
function assertEquals(a: unknown, b: unknown) { const x = JSON.stringify(a), y = JSON.stringify(b); if (x !== y) throw new Error(`esperado ${y}, veio ${x}`); }
import { abnt, juntar, normalizar, resumoDoIndice } from "./openalex.ts";
import { limparCitacoes, pesquisar, textoBase } from "./pesquisa.ts";

const work = (i: number, extra: any = {}) => ({
  id: `https://openalex.org/W${i}`, doi: `https://doi.org/10.1000/x${i}`, title: `Artigo ${i} sobre biossensores`,
  publication_year: 2020 + (i % 5), authorships: [{ author: { display_name: "Maria Clara Souza" } }, { author: { display_name: "João Silva" } }],
  primary_location: { source: { display_name: "Revista Teste" } }, open_access: { is_oa: i % 2 === 0 }, cited_by_count: i * 3,
  abstract_inverted_index: { "Um": [0], "estudo": [1], "sobre": [2], "sensores": [3] }, type: "article", ...extra,
});

Deno.test("resumo reconstruído do índice invertido", () => {
  assertEquals(resumoDoIndice({ mundo: [1], Olá: [0] }), "Olá mundo");
  assertEquals(resumoDoIndice(null), "");
});

Deno.test("normaliza DOI e link", () => {
  const a = normalizar(work(1));
  assertEquals(a.doi, "10.1000/x1");
  assertEquals(a.link, "https://doi.org/10.1000/x1");
  assertEquals(a.autores, ["Maria Clara Souza", "João Silva"]);
});

Deno.test("junta, tira repetidos e numera", () => {
  const l1 = [1, 2, 3].map((i) => normalizar(work(i)));
  const l2 = [3, 4].map((i) => normalizar(work(i)));
  const r = juntar([l1, l2]);
  assertEquals(r.length, 4);
  assertEquals(r[0].titulo, "Artigo 3 sobre biossensores"); // aparece nas duas consultas
  assertEquals(r.map((a) => a.n), [1, 2, 3, 4]);
});

Deno.test("referência ABNT só com metadados", () => {
  const [a] = juntar([[normalizar(work(7))]]);
  assertEquals(abnt(a), "SOUZA, M. C.; SILVA, J. Artigo 7 sobre biossensores. Revista Teste, 2022. DOI: 10.1000/x7.");
});

Deno.test("remove citações de artigos que não existem", () => {
  assertEquals(limparCitacoes("Já se sabe [1, 9] e também [12]. Ver [2-3].", 5), "Já se sabe [1] e também . Ver [2, 3].");
});

Deno.test("texto base usa proposta ou tema", () => {
  const t = textoBase({ titulo: "Sensor X", dados: { palavras_chave: "biossensor, leite" }, secoes: { problema: "Mastite" } }, "", null);
  assert(t.includes("Sensor X") && t.includes("biossensor") && t.includes("Mastite"));
  assert(textoBase(null, "Detecção precoce de mastite com biossensores", null).startsWith("TEMA:"));
});

Deno.test("pesquisa completa com IA e OpenAlex simulados; descarta citação inventada", async () => {
  const urls: string[] = [];
  const fetcher = (async (u: string) => {
    urls.push(u);
    const q = new URL(u).searchParams.get("search")!;
    const base = q.includes("milk") ? [1, 2, 3] : [3, 4];
    return new Response(JSON.stringify({ results: base.map((i) => work(i)) }), { status: 200 });
  }) as unknown as typeof fetch;
  let chamada = 0;
  const ia = (async () => {
    chamada++;
    if (chamada === 1) return { dados: { area: "Ciências Agrárias", conceitos: ["mastite", "biossensor"], consultas: ["biosensor mastitis milk", "biossensor mastite bovina", "early mastitis detection"] }, uso: {} };
    return { dados: {
      panorama: "Biossensores já detectam mastite [1][2]. Um estudo inexistente [40] diz outra coisa.",
      tendencias: ["Sensores em linha [3]"], trabalhos_mais_proximos: [{ n: 1, semelhanca: "mesmo alvo", diferenca: "custo" }, { n: 99, semelhanca: "x", diferenca: "y" }],
      lacunas: ["Validação em campo [4]"], novidade: { grau: "médio", justificativa: "Há trabalhos próximos [1]." },
      sugestoes: ["Citar [2]"], rascunho_secao: "A mastite causa perdas [1, 50].", artigos_relevantes: [1, 2, 77],
    }, uso: {} };
  }) as any;
  const r: any = await pesquisar("PROJETO: sensor de mastite", { desde: 2016, fetcher, ia });
  assertEquals(urls.length, 3);
  assert(urls[0].includes("from_publication_date%3A2016-01-01"));
  assertEquals(r.artigos.length, 4);
  assert(!r.sintese.panorama.includes("[40]"));
  assertEquals(r.sintese.rascunho_secao, "A mastite causa perdas [1].");
  assertEquals(r.sintese.trabalhos_mais_proximos.length, 1);
  assertEquals(r.sintese.trabalhos_mais_proximos[0].titulo, r.artigos[0].titulo);
  assertEquals(r.artigos.filter((a: any) => a.relevante).map((a: any) => a.n), [1, 2]);
  assert(r.artigos[0].referencia_abnt.includes("DOI:"));
});

Deno.test("OpenAlex fora do ar gera erro (para devolver o crédito)", async () => {
  const fetcher = (async () => new Response("erro", { status: 503 })) as unknown as typeof fetch;
  const ia = (async () => ({ dados: { area: "x", conceitos: [], consultas: ["a b c"] }, uso: {} })) as any;
  let erro = "";
  try { await pesquisar("x", { desde: 2016, fetcher, ia }); } catch (e) { erro = String(e); }
  assert(erro.includes("OpenAlex"));
});

Deno.test("sem artigos: resultado vazio, sem segunda chamada à IA", async () => {
  const fetcher = (async () => new Response(JSON.stringify({ results: [] }), { status: 200 })) as unknown as typeof fetch;
  let chamadas = 0;
  const ia = (async () => { chamadas++; return { dados: { area: "x", conceitos: [], consultas: ["a b c"] }, uso: {} }; }) as any;
  const r: any = await pesquisar("x", { desde: 2016, fetcher, ia });
  assertEquals(r.vazio, true);
  assertEquals(chamadas, 1);
});
