// Testes sem rede: OpenAlex e IA simulados. Rodar com: deno test supabase/functions/parceiros/
import { agregar, siglaUF } from "./fontes.ts";
import { buscarParceiros, textoBase } from "./parceiros.ts";

function assert(c: unknown, msg = "falhou"): asserts c { if (!c) throw new Error(msg); }
function assertEquals(a: unknown, b: unknown) { const x = JSON.stringify(a), y = JSON.stringify(b); if (x !== y) throw new Error(`esperado ${y}, veio ${x}`); }

const inst = (n: number, tipo = "education", pais = "BR") => ({ id: `https://openalex.org/I${n}`, display_name: `Instituição ${n}`, type: tipo, country_code: pais, ror: null });
const work = (n: number, autores: [number, any[]][]) => ({
  id: `https://openalex.org/W${n}`, doi: `https://doi.org/10.1/w${n}`, title: `Trabalho ${n} sobre biossensor`, publication_year: 2022, cited_by_count: n,
  authorships: autores.map(([a, insts]) => ({ author: { id: `https://openalex.org/A${a}`, display_name: `Pesquisador ${a}`, orcid: null }, institutions: insts })),
});
const TRABALHOS = [
  work(1, [[1, [inst(10)]], [2, [inst(20, "facility")]]]),
  work(2, [[1, [inst(10)]], [3, [inst(30, "company")]]]),
  work(3, [[1, [inst(10)]], [4, [inst(40, "education", "US")]]]),
  work(3, [[1, [inst(10)]]]), // repetido: não pode contar duas vezes
];

Deno.test("agrega instituições e pesquisadores, sem repetir trabalho e só Brasil", () => {
  const ag = agregar(TRABALHOS, { brasil: true });
  assertEquals(ag.total_trabalhos, 3);
  assertEquals(ag.instituicoes.map((i: any) => [i.openalex, i.artigos]), [["I10", 3], ["I30", 1], ["I20", 1]]);
  assert(!ag.instituicoes.some((i: any) => i.openalex === "I40"));
  assertEquals(ag.pesquisadores[0].nome, "Pesquisador 1");
  assertEquals(ag.pesquisadores[0].artigos, 3);
});

Deno.test("sigla do estado", () => {
  assertEquals(siglaUF("São Paulo"), "SP");
  assertEquals(siglaUF("Rio Grande do Sul"), "RS");
  assertEquals(siglaUF("Bavaria"), null);
});

Deno.test("texto base da proposta inclui estado e equipe", () => {
  const t = textoBase({ titulo: "Sensor", dados: { uf: "MG", porte: "ME" }, secoes: { equipe: "Dois engenheiros" } }, "", { titulo: "Edital X", parceriaIct: "Obrigatória", temas: [] });
  assert(t.includes("MG") && t.includes("Dois engenheiros") && t.includes("Obrigatória"));
});

Deno.test("busca completa: descarta candidato inventado, separa empresas e prioriza o mesmo estado", async () => {
  const urls: string[] = [];
  const fetcher = (async (u: string) => {
    urls.push(u);
    if (u.includes("/institutions")) return new Response(JSON.stringify({ results: [
      { id: "https://openalex.org/I10", geo: { city: "Belo Horizonte", region: "Minas Gerais" }, homepage_url: "https://ufmg.br" },
      { id: "https://openalex.org/I20", geo: { city: "Campinas", region: "São Paulo" } },
      { id: "https://openalex.org/I30", geo: { city: "Belo Horizonte", region: "Minas Gerais" } },
    ] }), { status: 200 });
    return new Response(JSON.stringify({ results: TRABALHOS }), { status: 200 });
  }) as unknown as typeof fetch;
  let chamada = 0;
  const ia = (async () => {
    chamada++;
    if (chamada === 1) return { dados: { competencias: [{ nome: "Eletroquímica", por_que: "sensor" }, { nome: "Validação em campo", por_que: "teste" }], consultas: ["biosensor mastitis", "electrochemical sensor milk", "biossensor leite"] }, uso: {} };
    return { dados: {
      candidatos: [
        { cod: "I2", papel: "Laboratório / ensaios e validação", aderencia: "alta", competencia: "Validação em campo", por_que: "Trabalho 1" },
        { cod: "I1", papel: "ICT executora ou coexecutora", aderencia: "alta", competencia: "Eletroquímica", por_que: "Três trabalhos" },
        { cod: "I3", papel: "Fornecedor de tecnologia ou insumo", aderencia: "média", competencia: "Eletroquímica", por_que: "Trabalho 2" },
        { cod: "I9", papel: "ICT executora ou coexecutora", aderencia: "alta", competencia: "x", por_que: "inventado" },
        { cod: "P1", papel: "Consultoria científica", aderencia: "alta", competencia: "Eletroquímica", por_que: "Três trabalhos" },
        { cod: "P2", papel: "Papel inventado", aderencia: "alta", competencia: "x", por_que: "x" },
      ],
      fornecedores: [{ categoria: "Fabricante de eletrodos", para_que: "sensor", como_encontrar: "ABIMO" }],
      competencias_sem_candidato: [], proximos_passos: ["Falar com o NIT"],
    }, uso: {} };
  }) as any;
  const r: any = await buscarParceiros("PROJETO: sensor", { desde: 2018, brasil: true, uf: "MG", fetcher, ia });
  assertEquals(urls.filter((u) => u.includes("/works")).length, 3);
  assert(urls[0].includes("authorships.institutions.country_code%3ABR"));
  assertEquals(r.instituicoes.map((i: any) => i.nome), ["Instituição 10", "Instituição 20"]); // MG primeiro (mesmo estado)
  assertEquals(r.instituicoes[0].mesmo_estado, true);
  assertEquals(r.instituicoes[0].cidade, "Belo Horizonte");
  assertEquals(r.empresas.map((i: any) => i.nome), ["Instituição 30"]);
  assertEquals(r.pesquisadores.map((p: any) => p.cod), ["P1"]);
  assertEquals(r.pesquisadores[0].estado, "Minas Gerais");
  assert(r.instituicoes[0].evidencias.length > 0);
  assertEquals(r.fornecedores.length, 1);
});

Deno.test("OpenAlex fora do ar gera erro (para devolver o crédito)", async () => {
  const fetcher = (async () => new Response("x", { status: 503 })) as unknown as typeof fetch;
  const ia = (async () => ({ dados: { competencias: [], consultas: ["a b c"] }, uso: {} })) as any;
  let erro = "";
  try { await buscarParceiros("x", { desde: 2018, brasil: true, fetcher, ia }); } catch (e) { erro = String(e); }
  assert(erro.includes("OpenAlex"));
});

Deno.test("nenhum candidato: resultado vazio sem segunda chamada à IA", async () => {
  const fetcher = (async () => new Response(JSON.stringify({ results: [] }), { status: 200 })) as unknown as typeof fetch;
  let n = 0;
  const ia = (async () => { n++; return { dados: { competencias: [{ nome: "A", por_que: "b" }], consultas: ["a b c"] }, uso: {} }; }) as any;
  const r: any = await buscarParceiros("x", { desde: 2018, brasil: true, fetcher, ia });
  assertEquals(r.vazio, true);
  assertEquals(n, 1);
});
