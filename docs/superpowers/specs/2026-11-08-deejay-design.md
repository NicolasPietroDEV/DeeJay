# DJ

Ferramenta web para buscar um lançamento, escolher o áudio no YouTube Music, baixar e organizar a coletânea com o beets, no formato de pastas que o Jellyfin lê. Um usuário, na rede privada, sem autenticação.

## Arquitetura

A interface é React com Vite. O backend é FastAPI. Em desenvolvimento, o Vite encaminha `/api` para o FastAPI. Na imagem, o Vite só gera os estáticos, e o FastAPI serve a interface e a API no mesmo processo, na porta **4410**.

A imagem inclui `beet`, `yt-dlp` e `ffmpeg`. O React não fala com MusicBrainz, YouTube nem beets. O FastAPI é o único cliente desses três.

| Caminho | Função |
|---|---|
| `MUSIC_DIR` (padrão `/music`) | Coletânea montada, a mesma que o Jellyfin lê |
| `BEETSDIR` (padrão `/data/beets`) | `config.yaml`, `deejay.yaml`, `library.db`, `jobs.json` e o marcador de catalogação |
| `/data/inbox` | Áudio baixado antes do beets organizar |

`config.yaml` é só do beets. `deejay.yaml` é só do DJ. O proxy e as preferências de listagem ficam no `deejay.yaml`, porque o beets recusa chave que não é dele.

Na subida, se `BEETSDIR`, `MUSIC_DIR` ou `/data/inbox` não existirem, o DJ cria os diretórios. Se `config.yaml` ou `deejay.yaml` não existirem, grava o padrão deste documento. Arquivo que já existe não é reescrito. O `library.db` nasce na primeira catalogação, pelo beets. Nada em `MUSIC_DIR` é movido nessa etapa.

A aplicação só permanece no ar se `MUSIC_DIR` e `BEETSDIR` forem graváveis e se `beet` e `yt-dlp` estiverem disponíveis.

## Telas

Quatro destinos: Buscar, Biblioteca, Processos e Ajustes. A interface é em português. O cabeçalho e o favicon usam `web/public/Deejay.png`, servido em `/Deejay.png`. A marca é branca sobre preto, então o fundo da aplicação é escuro. O texto alternativo é "DeeJay".

**Buscar.** Um campo livre, para faixa, álbum ou artista. O resultado são lançamentos do MusicBrainz: capa, artista, título, ano, tipo e número de faixas. Quando o acerto veio de uma gravação, a linha diz qual faixa levou àquele lançamento. Lançamento cujo `musicbrainz_albumid` já aparece nas tags da pasta aparece como já catalogado.

**Revisão.** A tracklist oficial. Em cada faixa: o candidato do YouTube Music, a confiança em porcentagem, até cinco alternativas e uma busca manual. Faixa sem candidato fica como não encontrada. Faixa já catalogada aparece como já na biblioteca e entra desmarcada. Nada baixa antes da confirmação. Se já existe processo em andamento, a confirmação avisa e segue. Se a catalogação inicial ainda não terminou, o aviso diz que a checagem de duplicata pode estar incompleta.

**Processos.** Fila, baixando, aguardando confirmação, importando, concluído, concluído com falhas, falha e interrompido. Mostra o progresso de cada faixa. Dá para sair e voltar. No máximo dois processos `yt-dlp` ao mesmo tempo, na busca de candidatos e no download. A importação no beets é uma por vez.

**Biblioteca.** A pasta `MUSIC_DIR` é a fonte da verdade. O DJ percorre os arquivos de áudio, lê as tags com mutagen e agrupa por artista e álbum, com capa do Cover Art Archive quando há `musicbrainz_albumid`. A busca filtra por nome. O `library.db` do beets não é necessário para listar.

**Ajustes.** Formulário das opções do dia a dia e, abaixo, o editor do `config.yaml`. São dois botões de gravar.

## Busca do lançamento

O texto vai à API do MusicBrainz, em lançamentos e em gravações, no máximo uma requisição por segundo, com User-Agent `DeeJay/0.1 (homelab music importer)`. Os dois resultados viram uma lista de até dez lançamentos.

`prefer_albums` (padrão ligado) ordena álbum, EP e single na frente dos demais tipos.

`ban_compilations` (padrão desligado) tira da busca o lançamento com tipo secundário compilation e o lançamento creditado a Various Artists. Trilha sonora e ao vivo permanecem quando o artista é outro. A Biblioteca e a checagem de duplicata continuam enxergando o que já está catalogado, inclusive coletânea. Se o filtro esvaziar a busca, a tela diz que só havia coletânea oculta.

## Revisão e confiança

A API traz título, número, duração e ids do MusicBrainz. Para cada faixa, o `yt-dlp` consulta a seção Songs do YouTube Music:

```text
https://music.youtube.com/search?q=<artista> <título>#songs
```

A busca manual usa a mesma URL, com o texto digitado. Vídeo comum do YouTube não entra na lista. Sem resultado no YouTube Music, a faixa fica não encontrada.

A confiança é calculada pelo DJ, de 0 a 100:

- 50% semelhança do título
- 20% artista presente no título ou no canal
- 30% duração perto da duração do MusicBrainz

Sem duração dos dois lados, os dois primeiros pesos se redistribuem. O YouTube não fornece essa nota.

A faixa está na biblioteca quando um arquivo de `MUSIC_DIR` traz o id da gravação nas tags. Na falta dele, a comparação é artista e título normalizados, lidos das tags ou, sem tags, do caminho do arquivo.

O proxy, quando preenchido, entra em toda chamada do `yt-dlp` como `--proxy`. Campo vazio omite a flag. Falha de proxy é erro de conexão e aponta para Ajustes. Não vira faixa inexistente.

## Download e importação

Confirmar cria um processo e devolve o aviso se for o caso, sem recusar o pedido. O estado fica em `$BEETSDIR/jobs.json`. Recarregar a página não perde a lista. Se o processo morre no meio, a próxima subida marca o job como interrompido. O áudio no inbox permanece.

Cada faixa escolhida é baixada para uma pasta própria do job no inbox. O `yt-dlp` extrai o áudio sem transcodificar (`-x`, sem `--audio-format`). Em seguida o DJ grava as tags com mutagen: artista, álbum, álbum-artista, título, número, data e ids do MusicBrainz. O beets não escolhe outro lançamento.

A importação da música nova é `beet import` no modo como está (`-A`), movendo só essa pasta do inbox (`-m`) para o `MUSIC_DIR`. Os arquivos que já estavam na coletânea não entram nesse comando. Mover do inbox para a biblioteca é o caminho normal: o arquivo passa a existir no destino.

A catalogação inicial roda quando não existe `$BEETSDIR/catalog.done`. O comando é `beet import` no modo como está, sem copiar, sem mover e sem gravar tag (`-A -C -W`), incremental, sobre o `MUSIC_DIR`. Ao terminar, o DJ grava o marcador. Interrompida, a próxima subida retoma. Essa catalogação nunca exclui arquivo nem pasta.

`import.incremental: yes` faz parte do `config.yaml` padrão para a retomada não reler pastas já catalogadas.

## Exclusão

O DJ não apaga áudio nem pasta por conta própria. Não chama `beet remove`. Não remove diretório da coletânea fora de uma exclusão confirmada.

A ação de duplicata no formulário é `skip`, `keep`, `remove`, `merge` ou `upgrade`. O padrão é `skip`. `skip` e `keep` não apagam.

`remove`, `merge` e `upgrade` podem apagar ou substituir. Se a biblioteca já tem item correspondente às faixas que entram, o processo para em **aguardando confirmação** e lista cada arquivo e cada pasta que sairia. A importação usa uma cópia temporária do `config.yaml` com `import.duplicate_action` igual à ação confirmada. O arquivo do usuário não muda por causa dessa execução.

O aceite é explícito, na tela Processos, nomeando a exclusão. Recusar aplica `skip` aos duplicados e deixa a coletânea como está. Sem resposta, nada é apagado. Se não há duplicata, a importação segue sem essa pausa.

Pasta da coletânea só sai se a exclusão confirmada a esvaziar, e essa pasta entra na mesma lista.

## Ajustes

O formulário grava só as chaves dele. O editor substitui o `config.yaml` inteiro. Antes de gravar o editor, o YAML é parseado e o `beet` valida. YAML inválido ou recusado pelo beets mantém o arquivo anterior. Se o YAML atual não puder ser lido, o formulário recusa gravar e aponta para o editor.

Chaves do formulário:

- Modelos de pasta: álbum, faixa avulsa e coletânea. A raiz é o `MUSIC_DIR`, só leitura.
- `prefer_albums` e `ban_compilations`, gravados no `deejay.yaml`.
- Proxy do yt-dlp, gravado no `deejay.yaml`.
- Formato do áudio baixado: `original`, `mp3`, `m4a`, `opus`, `flac` ou `wav`, gravado no `deejay.yaml`. `original` não passa `--audio-format` ao yt-dlp.
- Ação de duplicata: `skip`, `keep`, `remove`, `merge`, `upgrade`.
- Gravar tags nos arquivos novos. A catalogação inicial ignora esta opção.
- Limiares `strong_rec_thresh` e `medium_rec_thresh`.
- Plugins comuns: `fetchart`, `embedart`, `lyrics`, `lastgenre`, `ftintitle`. Qualquer outro plugin entra pelo editor.

O plugin `albumtypes` só formata rótulo de tipo no caminho. Não escolhe álbum em vez de coletânea. O padrão deixa os plugins vazios.

`config.yaml` criado quando falta:

```yaml
directory: <MUSIC_DIR>
library: <BEETSDIR>/library.db

paths:
  default: $albumartist/$album%aunique{}/$track $title
  singleton: $albumartist/Singles/$title
  comp: $albumartist/$album%aunique{}/$track $title

import:
  copy: no
  move: yes
  write: yes
  duplicate_action: skip
  incremental: yes

plugins: []

match:
  strong_rec_thresh: 0.04
  medium_rec_thresh: 0.25
  preferred:
    media: ['Digital Media|File', 'CD']
    original_year: yes
```

`%aunique{}` só acrescenta sufixo quando dois álbuns cairiam na mesma pasta. Coletânea usa o mesmo formato. O artista de coletânea no beets segue o crédito do lançamento, em geral Various Artists. Quem não quer isso nas buscas liga `ban_compilations`.

`deejay.yaml` criado quando falta:

```yaml
ytdlp_proxy: ""
prefer_albums: true
ban_compilations: false
search_concurrency: 1
audio_format: original
```

## API

| Método | Caminho | Uso |
|---|---|---|
| `GET` | `/api/health` | Saúde do processo |
| `GET` | `/api/search?q=` | Até dez lançamentos |
| `GET` | `/api/releases/{mbid}` | Tracklist oficial e marcas de biblioteca |
| `POST` | `/api/releases/{mbid}/candidates` | Candidatos do YouTube Music para as faixas |
| `POST` | `/api/candidates/search` | Busca manual de uma faixa |
| `POST` | `/api/jobs` | Confirma o download e cria o processo |
| `GET` | `/api/jobs` e `/api/jobs/{id}` | Lista e detalhe |
| `POST` | `/api/jobs/{id}/confirm-delete` | Aceita a lista de exclusão |
| `POST` | `/api/jobs/{id}/skip-duplicates` | Recusa e segue com `skip` |
| `POST` | `/api/jobs/{id}/retry-import` | Reimporta o inbox sem baixar de novo |
| `POST` | `/api/jobs/{id}/retry-track` | Baixa de novo uma faixa que falhou |
| `GET` | `/api/library?q=` | Biblioteca lida de `MUSIC_DIR` |
| `GET` e `PUT` | `/api/settings` | Formulário, inclusive `deejay.yaml` |
| `GET` e `PUT` | `/api/settings/beets` | Editor do `config.yaml` |

## Falhas

| Situação | Comportamento |
|---|---|
| MusicBrainz responde 503 ou cai | A consulta é repetida com espera exponencial (até 5 tentativas, respeitando `Retry-After`). Se todas falharem, a busca mostra o erro e preserva o texto |
| `yt-dlp` falha numa faixa da revisão | Só essa faixa fica não encontrada |
| Proxy falha | Erro de proxy, com indicação do campo em Ajustes |
| Uma faixa falha no download | As outras seguem. O job termina concluído com falhas e importa o que baixou |
| Todas as faixas falham, ou o `beet import` falha | Job em falha. O áudio fica no inbox. A saída do beets aparece no processo |
| Tentar de novo depois de falha na importação | Reimporta a pasta do inbox, sem baixar outra vez |
| Job concluído com faixas que falharam no download | Não baixa de novo sozinho. Cada faixa falha tem retry individual em Processos; o novo processo, a partir da revisão, busca só o que faltou |
| Pod cai no meio | Job interrompido. Inbox preservado |
| Catalogação inicial falha | Arquivos permanecem no lugar. A interface sobe e avisa que a duplicata está incompleta |
| Configuração inválida | O arquivo anterior permanece |

Disco cheio é falha do job. Nenhum arquivo da coletânea é apagado por causa dela.

## Deploy

A porta publicada é **4410** no container, no Compose e no Service. Não há mapeamento para 80 nem para 8000.

`Dockerfile` em dois estágios. O primeiro gera o React. O segundo instala Python, FastAPI, mutagen, o build estático, `beet`, `yt-dlp` e `ffmpeg`. O processo escuta em `0.0.0.0:4410` e roda com uid 1000.

`docker-compose.yml` publica `4410:4410` e monta a coletânea em `/music` e os dados em `/data`. `BEETSDIR=/data/beets`.

`deploy/k8s.yaml` traz:

- Deployment com uma réplica e estratégia Recreate. Dois pods dividindo o `library.db` não são suportados.
- `securityContext.fsGroup: 1000`.
- Service com `port` e `targetPort` 4410.
- PVC `deejay-data` (1Gi, ReadWriteOnce) para `/data`.
- O volume da coletânea referencia o PVC `deejay-music`, que o cluster já deve ter ligado à coletânea existente. Este arquivo não provisiona um disco vazio no lugar dela.

Liveness e readiness chamam `GET /api/health` na porta 4410. A rota responde 200 com a catalogação em andamento.

## Testes

A suíte não chama MusicBrainz nem YouTube.

- Unidade: confiança, ordenação de `prefer_albums`, corte de `ban_compilations`, criação dos YAML sem reescrever arquivo existente.
- O comando do `yt-dlp` usa a URL de Songs do YouTube Music. `--proxy` só aparece quando o campo está preenchido. O áudio é extraído sem `--audio-format`.
- O comando de importação nova é `-A -m` a partir do inbox. A catalogação inicial é `-A -C -W` sobre `MUSIC_DIR`. Nenhum comando do DJ é `beet remove`.
- Ação `remove`, `merge` ou `upgrade`, havendo duplicata, não roda o import destrutivo antes do aceite. Recusa gera configuração temporária com `skip`.
- API: busca esvaziada pelo filtro de coletânea, aviso ao iniciar outro processo, job concluído com uma faixa falha.
- React: a revisão mostra capa, confiança, faixa ausente, alternativas e o aviso de já estar na biblioteca. A biblioteca agrupa os arquivos por álbum.
- MusicBrainz: 503 repetido antes de desistir. Download aceita `--audio-format` só quando o ajuste não é `original`. Retry individual baixa só a faixa escolhida.

## Fora deste desenho

Conta de usuário, vários pods, transcodificação para MP3, busca em vídeo comum do YouTube e apagar a coletânea sem uma lista confirmada.
