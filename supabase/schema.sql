-- InovaBusca AI — banco de dados (Supabase / PostgreSQL)
-- Cole tudo no SQL Editor do Supabase e clique em "Run". Pode ser executado de novo sem perder dados.
-- As senhas ficam só no Supabase Auth (criptografadas); nenhuma tabela abaixo guarda senha.

-- ============ 1. BANCO DOS USUÁRIOS EXTERNOS ============
create table if not exists public.usuarios (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  nome text not null default '' check (char_length(nome) <= 150),
  whatsapp text not null default '' check (char_length(whatsapp) <= 30),
  instituicao text not null default '' check (char_length(instituicao) <= 200),
  perfil text not null default '' check (char_length(perfil) <= 60),
  uf text not null default '' check (char_length(uf) <= 2),
  consentimento_em timestamptz,
  criado_em timestamptz not null default now()
);
-- Autorização opcional para alertas, novidades e ofertas. Nula = não autorizou.
alter table public.usuarios add column if not exists aceita_mensagens_em timestamptz;

-- Projetos (TAP) de cada usuário
create table if not exists public.projetos (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  titulo text not null check (char_length(titulo) between 1 and 300),
  tap jsonb not null check (pg_column_size(tap) < 20000),
  alerta_ativo boolean not null default true,
  min_score int not null default 70 check (min_score between 0 and 100),
  editais_vistos text[] not null default '{}' check (pg_column_size(editais_vistos) < 60000),
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now(),
  unique (id, user_id)
);
create index if not exists projetos_user on public.projetos(user_id);

-- Pesquisas do Match a TAP: retrato do projeto e do ranking no dia da pesquisa
create table if not exists public.pesquisas (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  projeto_id uuid not null,
  titulo text not null check (char_length(titulo) between 1 and 300),
  tap jsonb not null check (pg_column_size(tap) < 20000),
  resultados jsonb not null check (jsonb_typeof(resultados) = 'array' and pg_column_size(resultados) < 60000),
  melhor_score int not null default 0 check (melhor_score between 0 and 100),
  situacao text not null default 'Em análise'
    check (situacao in ('Em análise','Edital escolhido','Proposta enviada','Aprovada','Não aprovada','Arquivada')),
  anotacoes text not null default '' check (char_length(anotacoes) <= 4000),
  criado_em timestamptz not null default now(),
  -- a pesquisa só pode apontar para projeto do próprio usuário
  foreign key (projeto_id, user_id) references public.projetos(id, user_id) on delete cascade
);
create index if not exists pesquisas_user on public.pesquisas(user_id);
create index if not exists pesquisas_projeto on public.pesquisas(projeto_id);

-- ============ 2. BANCO DO ADMINISTRADOR ============
create table if not exists public.administradores (
  id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  criado_em timestamptz not null default now()
);

create or replace function public.eh_admin() returns boolean
language sql stable security definer set search_path = '' as
$$ select exists (select 1 from public.administradores where id = (select auth.uid())) $$;

-- Só pode ser chamada pelo SQL Editor (dono do projeto), nunca pelo site.
create or replace function public.tornar_admin(p_email text) returns text
language plpgsql security definer set search_path = '' as $$
declare u uuid;
begin
  select id into u from auth.users where lower(email) = lower(trim(p_email));
  if u is null then raise exception 'Nenhuma conta com o e-mail %. Crie antes em Authentication > Users.', p_email; end if;
  insert into public.administradores(id, email) values (u, lower(trim(p_email))) on conflict (id) do nothing;
  return 'Administrador liberado: ' || lower(trim(p_email));
end $$;

-- ============ 3. CADASTRO AUTOMÁTICO E EXCLUSÃO ============
create or replace function public.ao_criar_conta() returns trigger
language plpgsql security definer set search_path = '' as $$
declare m jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
begin
  insert into public.usuarios(id, email, nome, whatsapp, instituicao, perfil, uf, consentimento_em, aceita_mensagens_em)
  values (new.id, coalesce(new.email, ''), left(coalesce(m->>'nome', m->>'full_name', m->>'name', ''),150), left(coalesce(m->>'whatsapp',''),30),
          left(coalesce(m->>'instituicao',''),200), left(coalesce(m->>'perfil',''),60), left(coalesce(m->>'uf',''),2),
          case when m->>'consentimento' = 'true' then now() end,
          case when m->>'mensagens' = 'true' then now() end)
  on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists ao_criar_conta on auth.users;
create trigger ao_criar_conta after insert on auth.users for each row execute function public.ao_criar_conta();

create or replace function public.ao_trocar_email() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.usuarios set email = coalesce(new.email,'') where id = new.id;
  update public.administradores set email = coalesce(new.email,'') where id = new.id;
  return new;
end $$;
drop trigger if exists ao_trocar_email on auth.users;
create trigger ao_trocar_email after update of email on auth.users for each row execute function public.ao_trocar_email();

-- LGPD: o usuário apaga a própria conta e tudo que é dele
create or replace function public.excluir_minha_conta() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'sem sessão'; end if;
  delete from auth.users where id = auth.uid();
end $$;

-- ============ 4. QUEM PODE O QUÊ ============
alter table public.usuarios enable row level security;
alter table public.projetos enable row level security;
alter table public.pesquisas enable row level security;
alter table public.administradores enable row level security;

revoke all on public.usuarios, public.projetos, public.pesquisas, public.administradores from public, anon, authenticated;
grant select on public.usuarios, public.administradores to authenticated;
grant update (nome, whatsapp, instituicao, perfil, uf, aceita_mensagens_em, consentimento_em) on public.usuarios to authenticated;
grant select, delete on public.projetos, public.pesquisas to authenticated;
grant insert (titulo, tap, alerta_ativo, min_score, editais_vistos) on public.projetos to authenticated;
grant update (titulo, tap, alerta_ativo, min_score, editais_vistos, atualizado_em) on public.projetos to authenticated;
grant insert (projeto_id, titulo, tap, resultados, melhor_score) on public.pesquisas to authenticated;
grant update (situacao, anotacoes) on public.pesquisas to authenticated;

revoke all on function public.tornar_admin(text), public.ao_criar_conta(), public.ao_trocar_email(),
  public.excluir_minha_conta(), public.eh_admin() from public, anon, authenticated;
grant execute on function public.eh_admin(), public.excluir_minha_conta() to authenticated;

-- Usuário: só o que é dele. Administrador: vê tudo (somente leitura).
drop policy if exists ver on public.usuarios;
create policy ver on public.usuarios for select to authenticated using (id = (select auth.uid()) or (select public.eh_admin()));
drop policy if exists editar on public.usuarios;
create policy editar on public.usuarios for update to authenticated using (id = (select auth.uid())) with check (id = (select auth.uid()));

drop policy if exists ver on public.projetos;
create policy ver on public.projetos for select to authenticated using (user_id = (select auth.uid()) or (select public.eh_admin()));
drop policy if exists criar on public.projetos;
create policy criar on public.projetos for insert to authenticated with check (user_id = (select auth.uid()));
drop policy if exists editar on public.projetos;
create policy editar on public.projetos for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists apagar on public.projetos;
create policy apagar on public.projetos for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists ver on public.pesquisas;
create policy ver on public.pesquisas for select to authenticated using (user_id = (select auth.uid()) or (select public.eh_admin()));
drop policy if exists criar on public.pesquisas;
create policy criar on public.pesquisas for insert to authenticated with check (user_id = (select auth.uid()));
drop policy if exists editar on public.pesquisas;
create policy editar on public.pesquisas for update to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy if exists apagar on public.pesquisas;
create policy apagar on public.pesquisas for delete to authenticated using (user_id = (select auth.uid()));

drop policy if exists ver on public.administradores;
create policy ver on public.administradores for select to authenticated using (id = (select auth.uid()) or (select public.eh_admin()));

-- =========================================================================
-- Curadoria dos editais do robô diário (dados/editais-robo.json)
-- 'publicado' aparece para todos no site; 'retido' só o administrador vê.
-- =========================================================================
create table if not exists public.curadoria_editais (
  edital_id   text primary key,
  decisao     text not null check (decisao in ('publicado', 'retido')),
  parecer     text,
  curador     text,
  payload     jsonb not null,
  decidido_em timestamptz not null default now(),
  decidido_por uuid default auth.uid()
);
alter table public.curadoria_editais enable row level security;
-- duas regras separadas: o visitante (anon) não pode chamar eh_admin()
create policy "publicados para todos" on public.curadoria_editais
  for select to anon, authenticated using (decisao = 'publicado');
create policy "admin ve tudo" on public.curadoria_editais
  for select to authenticated using (public.eh_admin());
create policy "admin registra decisao" on public.curadoria_editais
  for insert to authenticated with check (public.eh_admin());
create policy "admin altera decisao" on public.curadoria_editais
  for update to authenticated using (public.eh_admin()) with check (public.eh_admin());
create policy "admin apaga decisao" on public.curadoria_editais
  for delete to authenticated using (public.eh_admin());
grant select on public.curadoria_editais to anon, authenticated;
grant insert, update, delete on public.curadoria_editais to authenticated;

-- Alertas de match por e-mail (função alertas-match + Resend), aplicado na migração "alertas_por_email"
create extension if not exists pg_net;
create extension if not exists pg_cron;
alter table public.projetos add column if not exists editais_avisados text[] not null default '{}'::text[]
  check (pg_column_size(editais_avisados) < 60000);
-- senha interna (no Vault) que só o agendador e a função conhecem
-- select vault.create_secret(encode(extensions.gen_random_bytes(24), 'hex'), 'alertas_token', 'Chamada diária da função alertas-match');
create or replace function public.alertas_token_ok(t text) returns boolean
language sql security definer set search_path = '' as $$
  select exists (select 1 from vault.decrypted_secrets where name = 'alertas_token' and decrypted_secret = t);
$$;
revoke all on function public.alertas_token_ok(text) from public, anon, authenticated;
grant execute on function public.alertas_token_ok(text) to service_role;
-- todo dia às 07:07 (Brasília):
-- select cron.schedule('alertas-match-diario', '7 10 * * *', $$ select net.http_post(
--   url := 'https://zrwufsckryevlmwoblky.supabase.co/functions/v1/alertas-match',
--   headers := jsonb_build_object('Content-Type','application/json','x-alertas-token',(select decrypted_secret from vault.decrypted_secrets where name='alertas_token')),
--   body := '{}'::jsonb) $$);

-- Propostas no formato do template e robô de pré-análise (funcionalidade paga; ainda fora do site)
-- Migrações aplicadas: "propostas_e_pre_analises" e "creditos_pre_analise".
-- Tabelas: propostas (dono lê/edita; admin lê), pre_analises (só a função grava),
-- creditos e creditos_movimentos (dono vê; só admin ou o futuro webhook de pagamento adiciona).
-- Funções: gastar_credito(uuid,text) e devolver_credito(uuid,text), executáveis só pelo service_role.
-- Ver supabase/functions/pre-analise/index.ts.
-- Régua de avaliação por edital (migração "regua_de_avaliacao_dos_editais"): tabela editais_regua
-- (status rascunho | aprovada | sem_criterios). Funções: regua-edital (lê o PDF e extrai a régua; só admin)
-- e pre-analise (habilitação formal + nota de mérito pela régua aprovada; gasta 1 crédito).
-- Ambas precisam do segredo ANTHROPIC_API_KEY nas Edge Functions.

-- ============ PESQUISA CIENTÍFICA (2ª ferramenta paga; migração "pesquisa_cientifica") ============
-- Função pesquisa-cientifica: busca artigos no OpenAlex a partir da proposta (ou de um tema) e devolve
-- panorama da literatura, trabalhos mais próximos, lacunas, grau de novidade e rascunho da seção de
-- estado da arte, citando só artigos encontrados. Gasta 1 crédito (administrador não gasta).
-- Segredos: ANTHROPIC_API_KEY (obrigatório) e OPENALEX_MAILTO (opcional, e-mail de contato para o OpenAlex).
create table if not exists public.pesquisas_cientificas (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  proposta_id uuid references public.propostas(id) on delete set null,
  tema text not null check (char_length(tema) between 1 and 4000),
  total_artigos int not null default 0,
  novidade text check (novidade in ('alto','médio','baixo','indefinido')),
  resultado jsonb not null check (pg_column_size(resultado) < 400000),
  criado_em timestamptz not null default now()
);
create index if not exists pesquisas_cientificas_user on public.pesquisas_cientificas(user_id, criado_em desc);
alter table public.pesquisas_cientificas enable row level security;
revoke all on public.pesquisas_cientificas from public, anon, authenticated;
grant select, delete on public.pesquisas_cientificas to authenticated;  -- só a função grava (service_role)
drop policy if exists ver on public.pesquisas_cientificas;
create policy ver on public.pesquisas_cientificas for select to authenticated using (user_id = (select auth.uid()) or (select public.eh_admin()));
drop policy if exists apagar on public.pesquisas_cientificas;
create policy apagar on public.pesquisas_cientificas for delete to authenticated using (user_id = (select auth.uid()));

-- Créditos: o extrato passa a dizer em qual ferramenta o crédito foi usado (padrão continua "pré-análise").
drop function if exists public.gastar_credito(uuid, text);
drop function if exists public.devolver_credito(uuid, text);
create or replace function public.gastar_credito(p_user uuid, p_ref text, p_motivo text default 'pré-análise') returns boolean
language plpgsql security definer set search_path = '' as $$
begin
  update public.creditos set saldo = saldo - 1, atualizado_em = now() where user_id = p_user and saldo > 0;
  if not found then return false; end if;
  insert into public.creditos_movimentos(user_id, quantidade, motivo, referencia) values (p_user, -1, p_motivo, p_ref);
  return true;
end $$;
create or replace function public.devolver_credito(p_user uuid, p_ref text, p_motivo text default 'pré-análise') returns void
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.creditos(user_id, saldo) values (p_user, 1) on conflict (user_id) do update set saldo = public.creditos.saldo + 1, atualizado_em = now();
  insert into public.creditos_movimentos(user_id, quantidade, motivo, referencia) values (p_user, 1, 'devolução: falha na ' || p_motivo, p_ref);
end $$;
revoke all on function public.gastar_credito(uuid, text, text), public.devolver_credito(uuid, text, text) from public, anon, authenticated;
grant execute on function public.gastar_credito(uuid, text, text), public.devolver_credito(uuid, text, text) to service_role;

-- ============ PARCEIROS ESTRATÉGICOS (3ª ferramenta paga; migração "parceiros_estrategicos") ============
-- Função parceiros: identifica universidades, ICTs, empresas e pesquisadores que publicam sobre o que o
-- projeto precisa (OpenAlex, com os trabalhos como evidência), avalia papel e aderência por IA sem inventar
-- nomes e indica tipos de fornecedor a procurar. Gasta 1 crédito. Depende da migração "pesquisa_cientifica"
-- (motivo no extrato de créditos). Segredos: ANTHROPIC_API_KEY e, opcional, OPENALEX_MAILTO.
create table if not exists public.parceiros_buscas (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  proposta_id uuid references public.propostas(id) on delete set null,
  tema text not null check (char_length(tema) between 1 and 4000),
  total_candidatos int not null default 0,
  resultado jsonb not null check (pg_column_size(resultado) < 400000),
  criado_em timestamptz not null default now()
);
create index if not exists parceiros_buscas_user on public.parceiros_buscas(user_id, criado_em desc);
alter table public.parceiros_buscas enable row level security;
revoke all on public.parceiros_buscas from public, anon, authenticated;
grant select, delete on public.parceiros_buscas to authenticated;  -- só a função grava (service_role)
drop policy if exists ver on public.parceiros_buscas;
create policy ver on public.parceiros_buscas for select to authenticated using (user_id = (select auth.uid()) or (select public.eh_admin()));
drop policy if exists apagar on public.parceiros_buscas;
create policy apagar on public.parceiros_buscas for delete to authenticated using (user_id = (select auth.uid()));
