---
name: youtube-oauth-desktop
description: >-
  Configure a Google Cloud OAuth Desktop client for the YouTube Data API v3
  so a local publisher can authorize the scopes youtube.upload and
  youtube.force-ssl. Use when creating or recreating that client. The channel
  owner signs in themselves. Never ask for a password, and never read or
  repeat the client secret.
---

# Configurar OAuth Desktop da YouTube Data API v3

O guia oficial do cliente instalado está em
<https://developers.google.com/identity/protocols/oauth2/native-app>.

Pré-requisito: a pessoa dona do canal entra no Google Cloud Console no próprio
navegador e cria ou escolhe o projeto. Não peça a senha nem o código de 2FA.

1. Confirme o ID do projeto (aparece no seletor e em `console.cloud.google.com/home/dashboard?project=<ID>`).
2. Com `?project=<ID>` na URL:
   - Ativar a API: `https://console.cloud.google.com/apis/library/youtube.googleapis.com?project=<ID>`.
   - Tela de consentimento: `https://console.cloud.google.com/auth/overview?project=<ID>`. Se ainda não estiver configurada, comece, dê um nome ao app, use o e-mail da conta logada, escolha Público externo e deixe o status em Teste (Testing).
   - Usuário de teste: `https://console.cloud.google.com/auth/audience?project=<ID>`. Adicione a conta Google dona do canal.
   - Cliente: `https://console.cloud.google.com/auth/clients/create?project=<ID>`, tipo App para computador (Desktop), criar e baixar o JSON. Não leia nem relate o segredo.
   - Não altere faturamento e não apague recursos. Se a tela pedir senha ou 2FA, pare e devolva a tela para a pessoa.
3. Copie o JSON para o caminho que o publicador espera, por exemplo `%APPDATA%\motosempre-publisher\client_secret.json`. Não faça commit desse arquivo.
4. Rode o login do publicador na máquina da pessoa (`motosempre-publisher auth`). O navegador abre lá.
5. Oriente a pessoa: entrar com a conta dona do canal; em "app não verificado", clicar em Avançado e depois em Acessar; marcar os escopos `youtube.upload` e `youtube.force-ssl`; clicar em Continuar.
6. Confira no log que o token foi salvo e só então diga que está autorizado. O conteúdo do token não é mostrado. Nada é publicado sem a aprovação explícita da pessoa dona do canal.

Projeto em modo Teste tem a cota padrão da YouTube Data API v3 (cerca de 100 `videos.insert` por dia). Pedir cota acima disso passa pela auditoria descrita em
<https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits>.
