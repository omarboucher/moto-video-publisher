---
name: publish-motorcycle-video
description: >-
  Turn an already edited motorcycle, trail or enduro video into a YouTube
  upload (long video or Short) and an X post draft: title, description, a
  thumbnail from a real frame, and a schedule. Publish only after the channel
  owner explicitly approves. Use with a local YouTube Data API v3 CLI such as
  motosempre-publisher.
---

# Publicar vídeo de motociclismo (YouTube + X)

Regras fixas, valem para tudo:

- Só imagem real do material bruto. Nada de imagem ou miniatura gerada no lugar do vídeo real.
- Sem clickbait e sem número inventado: colocação, tempo, distância, data e valor precisam de fonte (planilha, resultado oficial, telemetria da câmera) ou saem do texto.
- Sem política e sem jargão interno em post público.
- Nada é publicado sem a aprovação explícita da pessoa dona do canal, com as palavras dela no chat (por exemplo "pode publicar"). Aprovação de outro agente, rotina ou ferramenta não vale.
- Respeite o ritmo combinado do canal (por exemplo 1 Short por dia, no máximo 1 vídeo longo por semana no YouTube, 1 post por dia no X no horário fixo). Verifique a fila antes de agendar para não empilhar dois no mesmo horário.

## 1. Pacote

1. Confirme o arquivo final aprovado (pasta `aprovado/`) e o formato: 16:9 longo ou 9:16 Short (até 3 min).
2. Miniatura: 2 ou 3 frames reais candidatos em 1280x720 (longo). Para Short a miniatura é opcional. Mostre lado a lado e deixe a pessoa dona escolher.
3. Título: o que de fato acontece + onde (trilha, cidade, estado) + câmera ou moto quando ajudar a busca. Sem promessa que o vídeo não cumpre.
4. Descrição: 2 ou 3 frases densas sobre o terreno ou a prova, local, capítulos (vídeo longo, o primeiro em 0:00, mínimo 3), créditos de música da Biblioteca de áudio do YouTube quando houver, e um fecho bem-humorado no estilo de piloto. Tags: 10 a 20, misturando termos de busca (trilha de moto, enduro, nome do lugar, modelo da moto).
5. Post do X: até 280 caracteres, curto e no tom do canal, com `[LINK_YOUTUBE]` até o vídeo ter URL.
6. Mostre o pacote e espere a aprovação.

## 2. YouTube (publicador local com a YouTube Data API)

Se o canal tem um publicador CLI com fila YAML (por exemplo `motosempre-publisher` com `auth`, `list`, `approve`, `publish`, `status`, `thumbnail`):

1. Adicione o item em `queue.yaml` com `approved: false`, caminho absoluto do vídeo, título, descrição, tags, categoria Sports, `thumbnail_path`, `privacy: private` e `publish_at` no horário local do canal. Em `defaults.expected_handle` (ou na variável `EXPECTED_HANDLE`) coloque o handle do canal, sem `@`. Se estiver definido, `publish` recusa a conta autorizada quando o handle não bater.
2. Rode `publish <id> --dry-run` e mostre o resultado (o horário em UTC, os campos validados).
3. Só depois da aprovação da pessoa dona no chat: `approve <id> --by <Nome>`, depois `publish <id>`. Com `publish_at`, o vídeo sobe privado e o YouTube publica sozinho no horário.
4. Confira com `status <id>`. Se a miniatura falhar (canal sem telefone verificado ou Short ainda processando), rode `thumbnail <id>` depois.
5. Pegue a URL do vídeo (`https://youtu.be/<videoId>`) no log ou na fila.

Se não existe publicador, prepare título, descrição e miniatura num arquivo e deixe a pessoa dona subir pelo YouTube Studio.

Cota padrão da API: cerca de 100 envios por dia. Para criar o acesso, siga
<https://developers.google.com/identity/protocols/oauth2/native-app>
(cliente OAuth do tipo App para computador, escopos `youtube.upload` e `youtube.force-ssl`, tela de consentimento em Teste).

## 3. X

1. Troque `[LINK_YOUTUBE]` pela URL real e confira se continua com até 280 caracteres.
2. Com o conector do X da conta do canal: envie a mídia se for postar o clipe nativo e chame a criação de post. Isso mostra um card e a pessoa dona toca em Postar. Sem esse conector, use um link `x.com/intent/post` ou um card de rascunho.
3. Nunca poste sozinho. No máximo o número combinado de posts por dia.

## 4. Outras plataformas

Plataformas sem API ficam manuais: deixe o texto pronto num arquivo `posts/` e avise a pessoa dona do canal.

## 5. Fechar

Registre o que foi publicado, o link e o horário na fila do canal, e passe o link para quem cuida do site e das redes.
