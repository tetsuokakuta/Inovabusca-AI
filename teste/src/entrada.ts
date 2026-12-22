// Ponte da página de teste: usa no navegador o MESMO código das funções pagas (supabase/functions),
// trocando só a chamada à IA (chave colada pelo testador) e sem Supabase, login ou créditos.
// Gerar teste/ferramentas.js: ver teste/README.md.
import { MODELO } from "../../supabase/functions/pesquisa-cientifica/claude.ts";
import { pesquisar, textoBase as baseCientifica } from "../../supabase/functions/pesquisa-cientifica/pesquisa.ts";
import { buscarParceiros, textoBase as baseParceiros } from "../../supabase/functions/parceiros/parceiros.ts";

// Mesmo pedido de claude.ts, feito do navegador com a chave do testador (não é salva em lugar nenhum).
export function iaComChave(chave: string, aoChamar?: (uso: any) => void) {
  return async (opts: { sistema: string; conteudo: unknown[]; ferramenta: { name: string; description: string; input_schema: unknown }; max_tokens?: number }) => {
    const r = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: { "x-api-key": chave, "anthropic-version": "2023-06-01", "content-type": "application/json", "anthropic-dangerous-direct-browser-access": "true" },
      body: JSON.stringify({ model: MODELO, max_tokens: opts.max_tokens ?? 8000, system: opts.sistema, tools: [opts.ferramenta],
        tool_choice: { type: "tool", name: opts.ferramenta.name }, messages: [{ role: "user", content: opts.conteudo }] }),
    });
    if (!r.ok) throw new Error(`Anthropic ${r.status}: ${(await r.text()).slice(0, 300)}`);
    const j = await r.json();
    const bloco = (j.content || []).find((c: any) => c.type === "tool_use");
    if (!bloco) throw new Error("a IA não devolveu o formato esperado");
    aoChamar?.(j.usage || {});
    return { dados: bloco.input, uso: j.usage || {} };
  };
}

export { MODELO, pesquisar, baseCientifica, buscarParceiros, baseParceiros };
