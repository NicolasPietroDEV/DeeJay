<p align="center">
  <img src="docs/readme-logo.png" width="128" alt="DeeJay">
</p>

<h1 align="center">DeeJay</h1>

<p align="center">
  Busque um lançamento, escolha o áudio no YouTube Music, baixe e organize a biblioteca no formato que o Jellyfin lê.
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?style=flat&logo=fastapi&logoColor=white">
  <img alt="React 18" src="https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black">
  <img alt="Vite 5" src="https://img.shields.io/badge/Vite-5-646CFF?style=flat&logo=vite&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white">
</p>

## O que é

DeeJay é uma ferramenta web para um usuário, na rede privada, sem autenticação. A interface é React. O FastAPI é o único processo que fala com o MusicBrainz, o yt-dlp e o beets. O áudio novo sai do YouTube Music (seção Songs), recebe as tags e entra na pasta que o Jellyfin já lê.

## Como funciona

```mermaid
flowchart LR
  ui["React"] --> api["FastAPI"]
  api --> mb["MusicBrainz"]
  api --> yt["yt-dlp"]
  api --> org["beets + mutagen"]
  org --> lib["Biblioteca Jellyfin"]
```

1. Buscar por artista, música ou álbum em um campo só.
2. Revisar as faixas e a confiança de cada candidato.
3. Baixar o áudio escolhido.
4. Importar do inbox para a biblioteca.
5. O Jellyfin lê a pasta já organizada.

## Funcionalidades

- Um campo de busca livre para artista, álbum ou música. As edições que casam aparecem juntas, em cards, com capa do Cover Art Archive.
- **Baixar só esta faixa**, direto do card, ou o álbum inteiro pela revisão. Faixas que falharam podem ser baixadas de novo uma a uma em Processos.
- Revisão com confiança calculada (título, artista e duração), troca de candidato e busca manual.
- Buscas no YouTube Music (Songs), uma por vez, com limite ajustável de 1 a 2.
- Processos com acompanhamento, progresso por faixa e retry individual. Dá para sair da página e voltar.
- Biblioteca lida direto da pasta `MUSIC_DIR`, agrupada por álbum, com busca por nome. Não depende do `library.db` do beets.
- Ajustes em seções: formato do áudio, buscas simultâneas, proxy, modelos de pasta, duplicatas, plugins e o editor do `config.yaml`.
- Tags gravadas com mutagen. A importação é do beets.
- Confirmação antes de qualquer exclusão (`remove`, `merge` ou `upgrade`).

## Capturas de tela

<table>
  <tr>
    <td align="center"><strong>Buscar</strong></td>
    <td align="center"><strong>Revisão</strong></td>
    <td align="center"><strong>Ajustes</strong></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/buscar.png" width="280" alt="Busca por Radiohead, Airbag e OK Computer"></td>
    <td><img src="docs/screenshots/revisao.png" width="280" alt="Revisão do álbum OK Computer, com a confiança de cada faixa"></td>
    <td><img src="docs/screenshots/ajustes.png" width="280" alt="Topo da tela de Ajustes"></td>
  </tr>
</table>

## Como rodar

A porta é **4410**.

### Docker Compose

```bash
docker compose up -d --build
```

Abre [http://localhost:4410](http://localhost:4410).

| Volume | Função |
| --- | --- |
| `${HOME}/Music:/music` | Pasta da biblioteca. Precisa ser gravável pelo uid 1000, o usuário do container. |
| `./data:/data` | beets, inbox e estado (`config.yaml`, `deejay.yaml`, `library.db`, processos). |

| Variável | Padrão |
| --- | --- |
| `MUSIC_DIR` | `/music` |
| `BEETSDIR` | `/data/beets` |
| `INBOX_DIR` | `/data/inbox` |

O Compose já define as três. A imagem inclui ffmpeg, beets, yt-dlp e Node.

### Desenvolvimento local

Python 3.11+, ffmpeg e Node.js instalados.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt beets "yt-dlp[default]"
cd web && npm install && npm run build && cd ..
MUSIC_DIR=... BEETSDIR=... INBOX_DIR=... \
  .venv/bin/uvicorn server.app:create_app --factory --port 4410
```

Troque `...` pelas pastas reais. Sem essas variáveis o processo usa os padrões da tabela acima.

### Kubernetes

O manifesto [`deploy/k8s.yaml`](deploy/k8s.yaml) sobe **1 réplica** (estratégia Recreate: dois pods no mesmo `library.db` não são suportados). O Service publica a porta 4410. O PVC `deejay-data` (1Gi) monta `/data`. O volume da coletânea aponta para o PVC `deejay-music`, que o cluster já deve ter ligado à biblioteca existente.

### YouTube e o runtime JavaScript

O yt-dlp precisa de um runtime JavaScript (Node.js 20+) para baixar do YouTube. Quando `node` está no PATH, o DeeJay acrescenta `--js-runtimes node` na chamada de download.

## Configuração

Na primeira subida, se `config.yaml` ou `deejay.yaml` não existirem, o DeeJay grava o padrão. Arquivo que já existe não é reescrito. O formulário em Ajustes grava as chaves do dia a dia. O editor substitui o `config.yaml` inteiro, depois de validar o YAML.

| Ajuste | Onde | Padrão |
| --- | --- | --- |
| Pasta da biblioteca e do banco | `config.yaml`: `directory`, `library` | `MUSIC_DIR` e `BEETSDIR/library.db` |
| Modelo de álbum, faixa avulsa e coletânea | `config.yaml`: `paths.default`, `paths.singleton`, `paths.comp` | `$albumartist/$album%aunique{}/$track $title`, `$albumartist/Singles/$title`, o mesmo do álbum |
| Ação de duplicata | `config.yaml`: `import.duplicate_action` | `skip` (`skip`, `keep`, `remove`, `merge`, `upgrade`) |
| Gravar tags na importação | `config.yaml`: `import.write` | `yes` |
| Limiares de recomendação | `config.yaml`: `match.strong_rec_thresh`, `match.medium_rec_thresh` | `0.04` e `0.25` |
| Plugins | `config.yaml`: `plugins` | `[]` (o formulário oferece `fetchart`, `embedart`, `lyrics`, `lastgenre`, `ftintitle`) |
| Formato do áudio baixado | `deejay.yaml`: `audio_format` | `original` (sem converter; também `mp3`, `m4a`, `opus`, `flac`, `wav`) |
| Proxy do yt-dlp | `deejay.yaml`: `ytdlp_proxy` | vazio (conexão direta) |
| Preferir álbuns na busca | `deejay.yaml`: `prefer_albums` | `true` |
| Ocultar coletâneas na busca | `deejay.yaml`: `ban_compilations` | `false` |
| Buscas simultâneas | `deejay.yaml`: `search_concurrency` | `1` (aceita 1 ou 2) |

## Segurança da biblioteca

A catalogação da primeira subida só lê o que já está no disco. O comando é `beet import -A -C -M -W` com uma cópia temporária do `config.yaml` em que mover, copiar e gravar tags ficam desligados. Nada da coletânea é apagado nem reescrito nessa etapa.

O que você baixa chega primeiro no inbox. A importação move essa pasta para a biblioteca. `skip` e `keep` não apagam. `remove`, `merge` e `upgrade` param e listam cada arquivo e cada pasta antes de continuar. Sem o seu aceite, a exclusão não acontece.

Faça um backup ou um snapshot da biblioteca antes de apontar o DeeJay para uma coletânea que você já usa.

## Testes

A suíte não chama MusicBrainz nem YouTube.

```bash
python -m pytest -q
cd web && npm test -- --run
```

Nesta árvore: **95** testes pytest e **39** testes Vitest.

## Estrutura do projeto

```text
server/                 FastAPI, MusicBrainz, yt-dlp, beets
web/                    React e Vite
tests/                  pytest
deploy/k8s.yaml         uma réplica e os PVCs
docs/superpowers/specs/ contrato do produto
docs/superpowers/plans/ planos de implementação
```

O desenho completo está em [`docs/superpowers/specs/2026-11-08-deejay-design.md`](docs/superpowers/specs/2026-11-08-deejay-design.md).

## Limites e avisos

- O MusicBrainz recebe no máximo 1 requisição por segundo, com User-Agent `DeeJay/0.1 (homelab music importer)`. Respostas 503 (servidor ocupado) são repetidas com espera exponencial e `Retry-After`.
- No máximo 2 processos yt-dlp ao mesmo tempo, na busca e no download. A importação no beets é uma por vez.
- Uso pessoal. Respeite os termos do YouTube e os direitos autorais do áudio.

## Feito com

Python, FastAPI, React, Vite, beets, mutagen, yt-dlp e ffmpeg.
