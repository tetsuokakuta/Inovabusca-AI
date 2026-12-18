# InovaBusca Radar — robô de busca de editais

## Arquitetura

```
        (todo dia 05:30, ou botão "Rodar robô")
 ┌──────────────┐   ┌───────────────┐   ┌───────────────┐   ┌────────────────────┐
 │ 30 fontes    │→  │ collectors.py │→  │ extract.py    │→  │ doublecheck.py     │
 │ sources.yaml │   │ aba "abertos" │   │ PDF → campos  │   │ 1) está na aba?    │
 └──────────────┘   │ + link do PDF │   │ prazo, teto…  │   │ 2) vigência válida?│
                    └───────────────┘   └───────────────┘   └─────────┬──────────┘
                                                              reprovou │ aprovou
                                                       ┌──────────────┘    └───────────────┐
                                                       ▼                                   ▼
                                            QUARENTENA (log de bloqueados)     FILA DE CURADORIA (pending)
                                                                                           │ admin assina (parecer)
                                                                                           ▼
 Site (usuário) ◄── GET /api/public ◄── PUBLICADO ──► pipeline.dispatch_alerts ──► match.py (TAP × edital)
 Site (admin)   ◄── /api/admin/*                                                          │ score ≥ mínimo
                                                                                          ▼
                                                                       alerts + e-mail (SMTP) + WhatsApp (webhook)
```

Princípio: **nada vai ao público sem passar pelo duplo check automático e pela assinatura do curador.**

| Arquivo | Função |
|---|---|
| `config/sources.yaml` | Fontes monitoradas (geradas dos conectores do site). Por fonte: `link_selector`, `include`, `exclude`, `render: js`, `max_itens`. |
| `radar/collectors.py` | Respeita robots.txt, identifica-se com User-Agent, pausa entre requisições, descobre links e PDFs. |
| `radar/extract.py` | Lê o PDF (pypdf) e extrai prazo, teto/mínimo/global, TRL, porte, contrapartida, parceria ICT, temas, UF. |
| `radar/doublecheck.py` | Check 1 (listagem oficial não indica encerrado) + Check 2 (data limite no PDF ≥ hoje). Sem data = quarentena. |
| `radar/pipeline.py` | Orquestra, aprova/rejeita, expira editais vencidos e dispara alertas (sem duplicar). |
| `radar/match.py` | Mesma regra de aderência do site. |
| `radar/notify.py` | E-mail SMTP e WhatsApp por webhook. Sem credenciais = simulação (só log). |
| `radar/api.py` | API usada pelo site; admin com `Authorization: Bearer ADMIN_TOKEN`; assinante com token próprio. |

## Subir

```bash
cp .env.example .env        # defina ADMIN_TOKEN, SMTP etc.
docker compose up -d        # API + agendador diário em :8000
# ou: pip install -r requirements.txt && python -m radar serve
python -m radar run --only finep cnpq   # rodar manualmente algumas fontes
pytest                      # testes (pip install -r requirements-dev.txt)
```

No site (`index.html`) edite `const API_BASE = '';` com a URL da API.
Entre em "Administrador" usando o `ADMIN_TOKEN` como senha. Publique a API em HTTPS e ajuste `CORS_ORIGINS`.

## Ajuste por fonte (importante)

Cada portal tem HTML próprio. Para cada fonte: rode `python -m radar run --only <id>`, veja quantos itens
vieram e ajuste `link_selector`/`include`/`exclude` no `sources.yaml`. Portais que montam a lista com JavaScript
precisam de `render: js` (hoje FAPERGS e FAPEMIG); fora do Docker, rode antes `playwright install chromium`.
Páginas que são a própria oportunidade, em fluxo contínuo, usam `pagina_unica: true` + `titulo` (ex.: `fapesp-eventos`).
Editais de apoio a eventos científicos são reconhecidos pelo título e classificados na modalidade "Apoio a Eventos Científicos".
Onde existir API ou RSS oficial (FINEP, CNPq, FAPs maiores), prefira-o e escreva um coletor dedicado.

## Limites conhecidos

- A extração do PDF é heurística: por isso tudo passa pela curadoria antes de publicar. PDFs escaneados (imagem) exigem OCR.
- Valores e prazos em tabelas complexas podem sair errados ou vazios; o duplo check manda para quarentena se não achar a data.
- SQLite atende bem a centenas de editais e assinantes; para volume maior, migre para PostgreSQL.
- Confira os termos de uso de cada portal antes de ligar o agendador.

## Busca ampliada (robô diário no GitHub Actions)

- **Caminho 1, buscador:** fontes com `modo: busca` (sites que proíbem robôs no robots.txt) e fontes com `busca:` que não respondem
  são consultadas pela Brave Search API, sem visitar o site. Precisa do segredo `BRAVE_API_KEY` no GitHub
  (Settings > Secrets and variables > Actions). Os achados vão à curadoria marcados como "Achado pelo buscador".
- **Caminho 2, robô no Brasil:** fontes com `rede: brasil` (CNPq, CAPES, Petrobras, SECTI-PE) recusam servidores fora do país.
  Cadastre um computador ou servidor no Brasil como runner do repositório com o rótulo `brasil` e crie a variável
  `RUNNER_BRASIL = sim`. Até lá, essas fontes usam o buscador.
