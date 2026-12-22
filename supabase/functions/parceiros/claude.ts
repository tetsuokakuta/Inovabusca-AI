// Chamada à API da Anthropic com saída estruturada (ferramenta obrigatória).
export const MODELO = "claude-sonnet-5-5";

export async function claudeJSON(opts: { sistema: string; conteudo: unknown[]; ferramenta: { name: string; description: string; input_schema: unknown }; max_tokens?: number }) {
  const chave = Deno.env.get("ANTHROPIC_API_KEY");
  if (!chave) throw new Error("falta o segredo ANTHROPIC_API_KEY");
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": chave, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({
      model: MODELO, max_tokens: opts.max_tokens ?? 8000, system: opts.sistema,
      tools: [opts.ferramenta], tool_choice: { type: "tool", name: opts.ferramenta.name },
      messages: [{ role: "user", content: opts.conteudo }],
    }),
  });
  if (!r.ok) throw new Error(`Anthropic ${r.status}: ${(await r.text()).slice(0, 300)}`);
  const j = await r.json();
  const uso = j.usage || {};
  const bloco = (j.content || []).find((c: any) => c.type === "tool_use");
  if (!bloco) throw new Error("a IA não devolveu o formato esperado");
  return { dados: bloco.input, uso };
}

