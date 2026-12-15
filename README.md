# InovaBusca AI

Radar de editais de fomento, subvenção e P&D privado (FINEP, CNPq, FAPs, Sebrae, Petrobras, Vale e outros),
com dois perfis: **usuário** (consulta pelo projeto/TAP e recebe alertas) e **administrador** (curadoria e edição de textos).

## Estrutura

| Pasta/arquivo | O que é |
|---|---|
| `index.html` | Site completo (React via CDN). Abre direto no GitHub Pages em modo demonstração. |
| `backend/` | Robô de busca automática, duplo check, curadoria, alertas e API. Veja `backend/README.md`. |

## Ver o site

Com o GitHub Pages ativo: `https://tetsuokakuta.github.io/Inovabusca-AI/`

Em modo demonstração (`API_BASE` vazio no `index.html`) FINEP, CNPq, FAPs e eventos científicos trazem editais reais, conferidos na fonte em 15/12/2026;
as demais fontes ainda são exemplos, com o selo "Exemplo: dados ilustrativos". As alterações ficam só no navegador.
Acesso de administrador na demonstração: senha `kakuta2026` (apenas demonstrativa, troque antes de divulgar).

## Ligar o robô

1. Suba o `backend/` em um servidor (Render, Railway, Fly.io ou VPS) — veja `backend/README.md`.
2. Em `index.html`, preencha `const API_BASE = 'https://sua-api...'`.
3. No servidor, coloque o endereço do Pages em `CORS_ORIGINS` e defina `ADMIN_TOKEN` no `.env` (nunca no GitHub).
