# Banco de dados (Supabase)

| Banco | Tabelas | Quem acessa |
|---|---|---|
| Usuários externos | `usuarios` (cadastro), `projetos` (TAP), `pesquisas` (histórico do Match a TAP) | Cada usuário vê e altera só o que é dele |
| Administrador | `administradores` | Administrador entra com e-mail e senha e vê tudo (somente leitura) |

As senhas ficam criptografadas no Supabase Auth, nunca nas tabelas nem no site.

## Ligar (uma vez)

1. Crie um projeto em https://supabase.com (região São Paulo) e guarde a senha do banco.
2. **SQL Editor**: cole todo o `schema.sql` e clique em **Run**.
3. **Authentication > Users > Add user**: crie o administrador com e-mail e uma senha forte, marcando a confirmação automática do e-mail.
4. **SQL Editor**: rode `select tornar_admin('email-do-administrador');`
5. **Authentication > URL Configuration**: em *Site URL* e *Redirect URLs*, coloque `https://inovabusca.com.br` em *Site URL* e acrescente `https://inovabusca.com.br/**` em *Redirect URLs*.
6. **Authentication**: tamanho mínimo de senha = 8.
7. **SMTP próprio** (Resend, Brevo etc.): sem ele o Supabase só envia e-mails de confirmação e de nova senha para a equipe do projeto, e usuários externos não conseguem concluir o cadastro.
8. No `index.html`, preencha `SUPABASE_URL` e `SUPABASE_KEY` (chave **publishable/anon**). Nunca use a chave `secret`/`service_role` no site.

## Tirar um administrador

`delete from administradores where email = 'email@exemplo.com';`

## Limites

- No plano gratuito o projeto é pausado após 1 semana sem uso e não há backup automático.
- As novas oportunidades aparecem em "Minha conta"; o aviso por e-mail/WhatsApp depende do robô (`backend/`) hospedado, que ainda usa um banco próprio.
- Textos do site e curadoria continuam salvos só no navegador do administrador.
