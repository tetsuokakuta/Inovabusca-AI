# InovaBusca AI

Radar de editais de fomento, subvenção e P&D privado (FINEP, CNPq, FAPs, Sebrae, Petrobras, Vale e outros),
com dois perfis: **usuário** (consulta pelo projeto/TAP e recebe alertas) e **administrador** (curadoria e edição de textos).

## Estrutura

| Pasta/arquivo | O que é |
|---|---|
| `index.html` | Site completo (React via CDN). Abre direto no GitHub Pages em modo demonstração. |
| `portfolio.html` | Portfólio T.P. KAKUTA, ligado ao site. Para editar textos na tela, abra `portfolio.html?editar=1` (não salva no GitHub). |
| `supabase/` | Banco de dados: cadastro de usuários, projetos, pesquisas do Match a TAP e administrador. Passo a passo em `supabase/README.md`. |
| `backend/` | Robô de busca automática, duplo check, curadoria, alertas e API. Veja `backend/README.md`. |

## Ver o site

Endereço do site: `https://inovabusca.com.br` (domínio próprio no GitHub Pages; o endereço antigo `https://tetsuokakuta.github.io/Inovabusca-AI/` redireciona para ele)

Em modo demonstração (`API_BASE` vazio no `index.html`) os editais são reais, conferidos em 15/12/2026, e não se atualizam sozinhos: sem o robô, é preciso editar o `index.html`. As alterações ficam só no navegador.
Acesso de administrador na demonstração: senha `kakuta2026` (apenas demonstrativa: não protege nada e deixa de valer quando o banco de dados é ligado).

## Ligar o robô

1. Suba o `backend/` em um servidor (Render, Railway, Fly.io ou VPS) — veja `backend/README.md`.
2. Em `index.html`, preencha `const API_BASE = 'https://sua-api...'`.
3. No servidor, coloque o endereço do Pages em `CORS_ORIGINS` e defina `ADMIN_TOKEN` no `.env` (nunca no GitHub).
