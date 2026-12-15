# O que o Karu usa além do código

Este documento lista o que precisa existir na máquina fora do repositório, para quê serve e com
que versão foi testado. As bibliotecas de Python e do Portal ficam travadas em `uv.lock` e
`portal/package-lock.json`, e o Dependabot cuida delas. Aqui estão só as ferramentas do sistema.

"Testado" quer dizer a versão que roda no servidor de uso real do projeto. "Recomendado" é a
versão a partir da qual o `karu doctor` deixa de avisar. Nenhuma das duas é uma garantia de que
versões mais antigas falham.

## Para instalar e rodar

| Ferramenta | Para quê | Mínimo | Testado |
| :--- | :--- | :--- | :--- |
| Linux com `systemd` | serviços do Portal e do Telegram | — | Ubuntu 26.04, Fedora 45, Manjaro |
| Python | o Karu | 3.12 | 3.12 (o `uv` instala) |
| `uv` | instala o Python e as bibliotecas | — | a versão atual do projeto |
| Node.js e `npm` | só para montar o Portal (`vite build`) | 22.12 | 22.22.1; recomendado 22.22.2 ou mais novo |

O `scripts/instalar.sh` recusa Node abaixo de 22.12 e avisa entre 22.12 e 22.22.1. O Node não é
necessário depois que o Portal está montado.

## Opcionais

| Ferramenta | Para quê | Recomendado | Testado |
| :--- | :--- | :--- | :--- |
| `ffmpeg` | converter o áudio do Telegram antes de transcrever | 7.0 ou mais novo | 8.0.1 |
| `whisper.cpp` (`whisper-cli`) e um modelo `ggml` | transcrever o áudio localmente, sem nuvem | — | a versão instalada em `/opt/whisper.cpp` |
| Syncthing | sincronizar o cofre entre máquinas | — | 1.29.5 |
| `restic` | backup cifrado do cofre ([backup](backup.md)) | — | 0.18.1 |
| Tailscale | acessar o Portal pelo celular ou outro computador | — | 1.104.5 |

Sem `ffmpeg` e `whisper.cpp`, o Karu funciona normalmente; só não transcreve áudio. O `ffmpeg`
merece atenção porque abre arquivos que chegam de fora: mantenha-o atualizado pelo gerenciador de
pacotes do sistema.

## Como conferir

`karu doctor` mostra o que foi encontrado. Ele avisa (⚠️) quando o `ffmpeg` está abaixo do
recomendado e diz "desligada" (sem alarme) quando `ffmpeg` ou `whisper.cpp` não estão instalados.
Para conferir a mão: `ffmpeg -version`, `node -v`, `restic version`, `syncthing --version`.
