# Publicar vídeo no YouTube pelo PC, só depois de aprovar

**Publicar vídeo no YouTube pelo PC**, com a YouTube Data API v3 oficial, só quando uma pessoa aprovou. O comando é `motosempre-publisher` (este repositório é `moto-video-publisher`): um programa de linha de comando para Windows. Feito para o canal Motosempre.

**Começar agora:** [Instalar](#instalação-no-windows) · [Primeiro envio em 5 passos](#primeiro-envio-em-5-passos) · [Skill para agentes](#skill-para-agentes)

## O que faz

- Envia para o YouTube vídeos que estão no seu disco, com título, descrição, tags, categoria, miniatura e idioma, a partir de uma fila em YAML.
- **Trava de aprovação:** só sobe item com `approved: true` gravado pelo comando `approve`. Sem aprovação, não envia, nem com `--force`.
- **Canal esperado configurável.** `defaults.expected_handle`, a variável `EXPECTED_HANDLE` ou `--expected-handle`. Se estiver definido, `publish` recusa o envio quando o handle da conta autorizada não é o mesmo. Isso evita publicar com um token preso no canal errado.
- **Agenda no horário de Brasília:** `publish_at` sem fuso é lido como America/Sao_Paulo e convertido para UTC.
- **Upload resumível** em pedaços de 8 MB, com até 8 novas tentativas em queda de conexão ou erro temporário.
- **Não duplica:** se o vídeo já tem id na fila, não sobe de novo.
- **Privado por padrão.** Depois do envio, relê a privacidade e avisa se o YouTube gravou outra coisa.
- `--dry-run` valida arquivo, título, tags, privacidade e horário sem abrir navegador e sem chamar a API.
- Testes unitários que não enviam nada (API simulada em memória).

## O que não faz

- Não aprova sozinho. A aprovação é sempre de uma pessoa.
- Não publica no X, não gera vídeo nem miniatura e não edita vídeo.
- Não pede o escopo amplo `youtube`: usa só `youtube.upload` e `youtube.force-ssl`.

## Instalação no Windows

PowerShell e um Python ligado ao OpenSSL 3.5 ou mais novo. No Windows, o instalador do python.org a partir do 3.13.16, ou do 3.14.8, traz esse OpenSSL. No Python 3.13 e 3.14, o httplib2 e o requests herdam a lista padrão desse OpenSSL: o grupo híbrido X25519MLKEM768 vem primeiro e os grupos clássicos continuam disponíveis. No Python 3.15 ou mais novo, os dois clientes oferecem só X25519MLKEM768. Se a execução de scripts estiver bloqueada, o `Bypass` abaixo vale só para esta janela:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
python -c "import ssl; print(ssl.OPENSSL_VERSION)"
motosempre-publisher --help
```

A linha do `ssl.OPENSSL_VERSION` tem de mostrar 3.5 ou mais novo. Se mostrar uma versão anterior, o programa para e explica. Se o comando `py` não existir, use `python -m venv .venv` no lugar de `py -3.14 -m venv .venv`, com um Python que já esteja no OpenSSL 3.5.

Dependências, de propósito poucas: `google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2` e `PyYAML`.

## Primeiro envio em 5 passos

1. No Google Cloud: ative a YouTube Data API v3, configure a tela de consentimento (Externo, em teste, a conta Google dona do canal como usuária de teste) e crie um cliente OAuth do tipo **App para computador**. Passo a passo em [Configurar o Google Cloud](#configurar-o-google-cloud).
2. Salve o JSON do cliente em `%APPDATA%\motosempre-publisher\client_secret.json` e rode `motosempre-publisher auth`. Entre com a conta dona do canal.
3. `Copy-Item .\queue.example.yaml .\queue.yaml`, apague `example: true`, preencha o vídeo e defina `defaults.expected_handle` com o handle do canal, sem `@`.
4. `motosempre-publisher publish SEU-ID --dry-run` até não ter erro.
5. `motosempre-publisher approve SEU-ID --by SeuNome` e depois `motosempre-publisher publish SEU-ID`.

O `--dry-run` não chama a API, então não confere o canal ao vivo. A conferência do handle acontece no `publish` de verdade. Se o handle autorizado for outro, o envio para e nada é enviado.

## Configurar o Google Cloud

Faça isto uma vez, com a conta Google dona do canal. O guia do cliente instalado está em [OAuth para apps nativos](https://developers.google.com/identity/protocols/oauth2/native-app).

1. Abra [Google Cloud Console](https://console.cloud.google.com/) e crie um projeto.
2. Ative a YouTube Data API v3 com o projeto certo selecionado no topo: [biblioteca da API](https://console.cloud.google.com/apis/library/youtube.googleapis.com). Botão **Ativar**.
3. Configure a tela de consentimento OAuth. No console isso aparece como **Google Auth Platform** ou como **APIs e serviços → Tela de permissão OAuth**.
   - Tipo de usuário: **Externo**.
   - Nome do app: o nome do seu canal. E-mail de suporte: o e-mail dessa conta Google.
   - Deixe o status em **Testando** (Testing).
   - Em usuários de teste, adicione a mesma conta do canal. Enquanto o app da Google não estiver verificado, só usuário de teste consegue autorizar.
   - Em acesso a dados (escopos), adicione só estes dois:
     - `https://www.googleapis.com/auth/youtube.upload`
     - `https://www.googleapis.com/auth/youtube.force-ssl`
4. Crie o cliente OAuth: **Clientes → Criar cliente → App para computador** (Desktop app). Não use “Aplicativo da Web”. O loopback do navegador só funciona no cliente Desktop.
5. Baixe o JSON. No PowerShell:

   ```powershell
   New-Item -ItemType Directory -Force -Path "$env:APPDATA\motosempre-publisher"
   Copy-Item .\client_secret.json "$env:APPDATA\motosempre-publisher\client_secret.json"
   ```

   Não mande esse arquivo para ninguém e não coloque no git. Ele identifica o seu projeto.
6. Na pasta do programa, rode `motosempre-publisher auth`. O navegador abre. Entre com a conta do canal. Se a Google disser que o app não foi verificado, isso é normal em projeto de teste: **Avançado**, depois acessar o app, e aceite os dois escopos.
7. O token fica em `%APPDATA%\motosempre-publisher\token.json`. O programa grava esse arquivo e não mostra o conteúdo. Se o login expirar de vez, apague o `token.json` e rode `auth` de novo.

O primeiro envio de verdade só deve acontecer depois desses passos, com um item seu na fila, `approved: true`, `expected_handle` preenchido e um `--dry-run` sem erro.

### Por que esses dois escopos

| Escopo | Para quê |
| --- | --- |
| [`youtube.upload`](https://developers.google.com/youtube/v3/docs/videos/insert) | `videos.insert`, que é o envio do arquivo. A página de [`thumbnails.set`](https://developers.google.com/youtube/v3/docs/thumbnails/set) também lista esse escopo para a miniatura. |
| [`youtube.force-ssl`](https://developers.google.com/youtube/v3/docs/videos/update) | `videos.update` (editar título, descrição, tags, privacidade) e a leitura de vídeo privado em [`videos.list`](https://developers.google.com/youtube/v3/docs/videos/list). O `youtube.upload` sozinho não cobre edição nem o comando `status`. |

O escopo amplo `youtube` também autorizaria tudo isso, e ainda comentários e playlists. O programa não pede esse escopo.

### Cota e auditoria

A página oficial é [Quota and Compliance Audits](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits). O que ela dizia na redação deste README:

- Um projeto novo tem, por dia, 100 envios (`videos.insert`), 100 `search.list` e 10.000 unidades para as outras chamadas.
- Vídeo enviado por projeto ainda sem auditoria **não é mais forçado a privado**. Dá para pedir `public` ou `unlisted` dentro dessa cota, sem auditoria. Essa regra mudou em 2 de novembro de 2026. A restrição antiga (julho de 2020) não vale mais.
- Auditoria entra quando você precisa de cota **acima** do padrão. O formulário oficial, ligado nessa página, é o [YouTube API Services - Audit and Quota Extension Form](https://support.google.com/youtube/contact/yt_api_form).

Para um canal só, 100 envios por dia costuma bastar. Confira a página oficial no dia em que for usar: os números de cota mudam.

O programa sempre relê o status depois do envio. Se você pediu público ou não listado e o YouTube gravou privado, ele diz isso com clareza. Não é sucesso silencioso. Confira de novo com:

```powershell
motosempre-publisher status ID-DO-ITEM
```

Privado nessa situação pode ser padrão da conta, agendamento (`publish_at` deixa o vídeo privado até a hora) ou uma restrição da plataforma. Agendamento de propósito não é bloqueio: o programa avisa que o vídeo fica privado até o horário e depois o YouTube o torna público.

## Fila (`queue.yaml`)

Copie a fila de exemplo e edite:

```powershell
Copy-Item .\queue.example.yaml .\queue.yaml
```

`queue.yaml` fica de fora do git. É a sua fila de trabalho. O modelo comentado, com caminho genérico, está em `queue.example.yaml`. Um item mínimo:

```yaml
defaults:
  expected_handle: seucanal
  category: Sports
  privacy: private
  language: pt-BR
  made_for_kids: false
  timezone: America/Sao_Paulo

items:
  - id: exemplo-trilha-serra
    example: true
    approved: false
    video_path: 'D:\videos\aprovado\vídeo final.mp4'
    title: 'EXEMPLO — não publicar — Trilha na Serra'
    privacy: private
    publish_at: '2026-12-20T18:00:00'
```

`example: true` existe só no modelo. O programa recusa enviar e recusa aprovar esse item, mesmo que alguém mude `approved` para `true`. No item real, apague `example`.

`publish_at` sem fuso é horário de Brasília (America/Sao_Paulo). Caminho com espaço e acento funciona: o Python abre o arquivo direto.

### Por que a fila é YAML

A descrição do vídeo é um texto longo, com parágrafo e acento, e o YAML deixa isso legível. Dá para comentar o arquivo enquanto você edita. JSON também guardaria os mesmos campos, mas texto de várias linhas nele é pior de manter à mão.

Ao aprovar ou publicar, o programa regrava `queue.yaml`. Comentário que você tiver colocado dentro desse arquivo se perde. O modelo comentado é o `queue.example.yaml`.

### Campos do item

| Campo | Significado |
| --- | --- |
| `id` | Identificador único, sem espaço. Usado nos comandos. |
| `example` | `true` só no modelo. O programa recusa enviar e recusa aprovar. |
| `approved` | Só o booleano `true` libera o envio. `false`, vazio ou o texto `"true"` são recusa. Quem marca é o comando `approve`. |
| `approved_by`, `approved_at` | Preenchidos pelo `approve`. O horário leva o fuso de Brasília. |
| `video_path` | Caminho local do arquivo. Pode ter espaço e acento. |
| `title`, `description`, `tags` | Metadados. Título até 100 caracteres, descrição até 5000, tags até 500 caracteres no total. |
| `category` | Padrão `Sports` (id 17 da API), que é o encaixe de enduro e trilha. `Autos` (id 2) existe para vídeo mais de moto do que de trilha. Dá para mudar em `defaults` ou no item. |
| `thumbnail_path` | Opcional. JPG ou PNG. Short pode ficar sem. |
| `short` | `true` se for Short 9:16. O programa espera o processamento antes da miniatura, porque a API pede isso para Short. |
| `privacy` | `private`, `unlisted` ou `public`. Padrão `private`. Também aceita `privado`, `não listado` e `público`. |
| `publish_at` | Opcional. ISO sem fuso = horário de Brasília. Exemplo: `2026-12-20T18:00:00`. |
| `made_for_kids` | Padrão `false`. Vai em `status.selfDeclaredMadeForKids`. |
| `language` | Padrão `pt-BR`, em `defaultLanguage` e `defaultAudioLanguage`. |
| `youtube` | Preenchido pelo programa depois do envio: id, URL, privacidade lida de volta, erro. Não invente um id. |

Em `defaults`, `expected_handle` é o handle do canal, sem `@`.

O programa sempre manda `privacyStatus`. Se o campo faltar na API, o padrão do YouTube hoje é público. Aqui o padrão da fila é privado, para um esquecimento não publicar aberto.

Também manda `containsSyntheticMedia: false`.

## Comandos e fluxo de aprovação

```powershell
motosempre-publisher auth
motosempre-publisher list
motosempre-publisher approve serra --by SeuNome
motosempre-publisher publish serra --dry-run
motosempre-publisher publish serra
motosempre-publisher publish --due
motosempre-publisher status serra
motosempre-publisher thumbnail serra
```

`--queue`, `--client-secrets`, `--token`, `--log`, `--expected-handle` e `--allow-other-channel` valem para todos. Sem `--queue`, ele usa `queue.yaml` na pasta atual. O log padrão é `publish-log.jsonl` ao lado da fila.

A ordem para um vídeo ir ao ar:

1. O item entra na fila com `approved: false`.
2. `publish ID --dry-run` confere arquivo e metadados. Não abre navegador e não chama a API.
3. Uma pessoa roda `approve ID --by SeuNome`. Isso só grava `approved: true`, `approved_by` e `approved_at`. Não envia vídeo.
4. `publish ID` envia, se o handle da conta autorizada for o handle esperado.

`publish ID` envia esse item. Se ele já tem `youtube.video_id`, não envia de novo. `--force` manda outra cópia e guarda o id antigo em `youtube.history`. `--force` não fura aprovação nem o item de exemplo.

`publish --due` envia os itens aprovados, que não são exemplo, ainda sem vídeo, e cujo horário já chegou. Item sem `publish_at` entra no `--due`. Item com horário no futuro fica de fora. O mesmo confronto de handle vale para cada envio.

`status` relê a privacidade no YouTube e atualiza a fila. `status --dry-run` mostra só o que já está gravado na fila.

`thumbnail` tenta a miniatura de um vídeo que já subiu, sem mandar o arquivo de novo. Também recusa se o handle autorizado não for o esperado.

### Canal esperado

A ordem é `--expected-handle`, depois a variável de ambiente `EXPECTED_HANDLE`, depois `defaults.expected_handle` na fila. A primeira opção não vazia vence. O valor é comparado com o `customUrl` que a API devolve para a conta do token, sem diferenciar maiúsculas e sem o `@`.

- Handle definido e diferente do canal autorizado: `publish` recusa e não chama `videos.insert`.
- Handle definido e a API não devolve `customUrl`: também recusa. Título parecido não libera o envio.
- Handle ausente: `publish` recusa, com a instrução de configurar o canal. Sem essa trava, um token antigo pode apontar para outra conta.
- `--allow-other-channel` segue mesmo assim e imprime o nome do canal. Use só depois de ler esse nome e ter certeza.

### Agendamento

`publish_at` sem fuso é `America/Sao_Paulo`. `2026-12-20T18:00:00` vira `2026-12-20T21:00:00Z` em `status.publishAt`. O Brasil não usa mais horário de verão; o fuso do sistema continua valendo para datas antigas, em que o offset era outro.

O YouTube só aceita `publishAt` com `privacyStatus: private`, e na hora marcada torna o vídeo **público**. Não dá para agendar “não listado” por esse campo. Se `privacy` não for `private` e o horário for no futuro, o programa recusa.

Para o YouTube soltar o vídeo sozinho: deixe `privacy: private`, ponha `publish_at` no futuro e rode `publish ID` **antes** da hora. O arquivo sobe agora, fica privado, e o YouTube publica no horário.

`publish --due` não adianta esse envio. Ele sobe quando a hora já chegou (ou quando não há hora). Se o horário já passou, `publishAt` não é enviado, porque a API rejeita instante no passado. O vídeo sobe na hora, com a `privacy` do item. Um aviso diz que o agendamento ficou para trás.

Uma tarefa por hora, com caminho absoluto da fila:

```powershell
motosempre-publisher publish --due --queue C:\caminho\moto-video-publisher\queue.yaml
```

### Envio resumível

O arquivo sobe em pedaços de 8 MB, com barra de progresso. Queda de conexão, timeout e resposta 429/500/502/503/504 tentam de novo no mesmo upload, com espera crescente, até 8 vezes. Cota diária não entra nessa repetição: o programa para e explica em português, com o link do formulário de cota.

Se a miniatura for recusada porque o canal não tem telefone verificado, ou porque um Short ainda não terminou de processar, o vídeo permanece enviado. A fila guarda `thumbnail_error`. A verificação do canal é [youtube.com/verify](https://www.youtube.com/verify). A ajuda da miniatura é [este artigo](https://support.google.com/youtube/answer/72431). Depois rode `motosempre-publisher thumbnail ID`.

O id do vídeo é gravado na fila assim que o YouTube devolve, antes da miniatura. Uma segunda rodada não cria outro vídeo, a menos que você passe `--force`.

## Testes

Os testes não enviam nada. A API é um dublê em memória.

```powershell
python -m unittest discover -s tests -v
```

Eles cobrem a recusa sem aprovação, a recusa quando o handle autorizado não é o esperado, a conversão Brasília → UTC (incluindo o horário de verão antigo de 2018, para não cravar −3), a fila de exemplo, o pulo quando já existe id de vídeo, a detecção de privado diferente do pedido, o `--dry-run` sem credencial e a repetição em queda de conexão.

## Segurança

- **Nunca faça commit de `client_secret.json` nem de `token.json`.** O `.gitignore` bloqueia os dois, mais `credentials*.json`, `.env`, `*.pem`, `*.key`, `queue.yaml` e `publish-log.jsonl`.
- Não mande esses arquivos para ninguém, nem em print. Se algum vazar, apague o cliente OAuth no Google Cloud, crie outro e rode `auth` de novo.
- O token fica em `%APPDATA%\motosempre-publisher\`, fora da pasta do projeto. O programa não imprime o conteúdo.
- Mensagens de erro apagam `access_token`, `refresh_token`, `client_secret` e `id_token`.

## Skill para agentes

Há dois roteiros genéricos em `skills/`, no formato `SKILL.md`:

- `skills/youtube-oauth-desktop/SKILL.md` — criar o cliente OAuth Desktop. O passo a passo oficial é [OAuth para apps nativos](https://developers.google.com/identity/protocols/oauth2/native-app).
- `skills/publish-motorcycle-video/SKILL.md` — do vídeo de moto, trilha ou enduro já editado até a fila do YouTube e o rascunho do post no X.

As regras: só imagem real, sem clickbait, sem número sem fonte e nada publicado sem a aprovação da pessoa dona do canal.

## Licença

MIT. Veja `LICENSE`.

## Créditos

Feito para o canal Motosempre.

Site: [motosempre.com.br](https://www.motosempre.com.br/) · YouTube: [@motosemprenow](https://www.youtube.com/@motosemprenow) · X: [@motosemprenow](https://x.com/motosemprenow)

## English

**YouTube upload API Python CLI with an approval gate.** `motosempre-publisher` (this repository is `moto-video-publisher`) uploads videos a person already approved to YouTube through the official YouTube Data API v3. OAuth Desktop app only. Scopes are `youtube.upload` and `youtube.force-ssl`. It schedules in America/Sao_Paulo, uploads in resumable 8 MB chunks with retries, never re-uploads an item that already has a video id, and defaults to private. `--dry-run` validates without calling the API. It does not approve anything by itself, does not post to X and does not generate media. Built for the Motosempre channel. License: MIT.

### What it does

- Reads a YAML queue of local video files and uploads one item at a time.
- Uploads only when `approved` is the boolean `true`, written by `motosempre-publisher approve`. `--force` does not skip that gate.
- If an expected channel handle is set, a real `publish` refuses to upload when the authorized channel's handle does not match. A token stuck on the wrong account cannot publish.
- `publish_at` without a timezone is America/Sao_Paulo and is sent to the API as UTC.
- Resumable upload in 8 MB chunks, up to 8 retries on disconnect, timeout, 429 or 5xx.
- Skips an item that already has `youtube.video_id`.
- Default privacy is private. After upload it reads privacy back and says so if YouTube stored something else.

### Setup

Windows, PowerShell, and a Python linked to OpenSSL 3.5 or newer. The python.org installers from 3.13.16 and from 3.14.8 ship that OpenSSL. On Python 3.13 and 3.14, httplib2 and requests inherit that OpenSSL's default group list: X25519MLKEM768 comes first and the classical groups stay available. On Python 3.15 or newer, both clients offer only X25519MLKEM768.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .
python -c "import ssl; print(ssl.OPENSSL_VERSION)"
```

`ssl.OPENSSL_VERSION` must print 3.5 or newer. An older OpenSSL stops the program before it uploads.

In Google Cloud, once:

1. Create a project and enable the YouTube Data API v3.
2. Configure the OAuth consent screen as **External**, leave it in **Testing**, and add the channel owner's Google account as a test user. Official guide: [OAuth 2.0 for installed apps](https://developers.google.com/identity/protocols/oauth2/native-app).
3. Add only these scopes:
   - `https://www.googleapis.com/auth/youtube.upload`
   - `https://www.googleapis.com/auth/youtube.force-ssl`
4. Create an OAuth client of type **Desktop app**. Do not use a Web application client.
5. Save the downloaded JSON as `%APPDATA%\motosempre-publisher\client_secret.json`.
6. Run `motosempre-publisher auth` and sign in as the channel owner. While the app is in Testing, an "unverified app" warning is expected: Advanced, then continue, then accept the two scopes.

The token is stored at `%APPDATA%\motosempre-publisher\token.json`, outside the project tree. Never commit `client_secret.json` or `token.json`.

A new project’s default quota is documented on [Quota and Compliance Audits](https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits). Check that page for the current daily `videos.insert` limit. An audit is how you ask for more than the default.

### queue.yaml

```powershell
Copy-Item .\queue.example.yaml .\queue.yaml
```

`queue.yaml` is gitignored. The example item is marked `example: true` and cannot be approved or uploaded. Copy the fields into a real item and remove `example`. Set the channel handle without `@`:

```yaml
defaults:
  expected_handle: yourchannel
  category: Sports
  privacy: private
  language: pt-BR
  timezone: America/Sao_Paulo

items:
  - id: serra
    approved: false
    video_path: 'D:\videos\aprovado\vídeo final.mp4'
    title: 'Trail ride'
    description: 'What actually happened on the trail.'
    tags: [enduro, trail]
    privacy: private
    publish_at: '2026-12-20T18:00:00'
```

`publish_at` with no offset is Brasília time. Paths may contain spaces and accents.

Handle lookup order: `--expected-handle`, then the `EXPECTED_HANDLE` environment variable, then `defaults.expected_handle`. On a real upload the program compares that value to the authorized channel’s `customUrl`. A different handle, a missing handle, or no expected handle at all stops the upload before `videos.insert`. `--allow-other-channel` proceeds and prints the channel name. Use it only after you have read that name. `--dry-run` does not call the API, so it does not perform this live check.

### Approval flow

1. The queue item stays `approved: false`.
2. `motosempre-publisher publish ITEM --dry-run` checks the file, title, tags, privacy and schedule. It does not open a browser and does not call the API.
3. A person runs `motosempre-publisher approve ITEM --by YourName`. That only writes `approved: true`, `approved_by` and `approved_at`. It does not upload.
4. `motosempre-publisher publish ITEM` uploads if the authorized channel handle matches the expected handle. With a future `publish_at` and `privacy: private`, YouTube keeps the video private until that time and then makes it public.

`publish --due` uploads every approved, non-example item that has no video id yet and whose time has arrived. The same handle check applies. `status ITEM` reads privacy back. `thumbnail ITEM` sets a thumbnail on a video that is already uploaded.

Nothing in this tool posts to X or approves an item on its own. Agent notes for the YouTube plus X draft live in `skills/publish-motorcycle-video/SKILL.md`. OAuth setup notes live in `skills/youtube-oauth-desktop/SKILL.md`.
