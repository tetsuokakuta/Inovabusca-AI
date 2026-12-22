# Laboratório das ferramentas pagas (página de teste)

Endereço: https://inovabusca.com.br/teste/ (fora do menu do site e marcada para não aparecer no Google).

Roda no navegador o mesmo código das funções `supabase/functions/pesquisa-cientifica` e `supabase/functions/parceiros`,
sem Supabase, login ou créditos. A IA usa a chave da API Anthropic colada pelo testador, que fica só na aba aberta.
A busca de artigos e de instituições vai direto do navegador para a base pública OpenAlex.

## Atualizar depois de mudar as funções

`teste/ferramentas.js` é gerado; não edite à mão. Na raiz do repositório:

    npx esbuild@0.24 teste/src/entrada.ts --bundle --format=esm --target=es2020 --outfile=teste/ferramentas.js \
      --banner:js="// GERADO por esbuild a partir de teste/src/entrada.ts e supabase/functions. Não editar à mão."

## Testes automáticos das funções

    deno test --allow-env supabase/functions/
