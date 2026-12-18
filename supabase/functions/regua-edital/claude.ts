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

// Baixa o PDF e devolve como bloco "document" (base64). Limite de 30 MB.
export async function blocoPdf(url: string) {
  const r = await fetch(url, { headers: { "User-Agent": "InovaBuscaBot/1.0 (+https://inovabusca.com.br)" } });
  if (!r.ok) throw new Error(`não consegui baixar o PDF (${r.status})`);
  const buf = new Uint8Array(await r.arrayBuffer());
  if (buf.length > 30_000_000) throw new Error("PDF maior que 30 MB");
  if (!(buf[0] === 0x25 && buf[1] === 0x50 && buf[2] === 0x44 && buf[3] === 0x46)) throw new Error("o link não é um PDF");
  let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  return { type: "document", source: { type: "base64", media_type: "application/pdf", data: btoa(bin) } };
}
