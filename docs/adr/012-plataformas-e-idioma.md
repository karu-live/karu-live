# ADR 012: plataformas suportadas e idioma do projeto

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

Uma equipe pequena não consegue sustentar todos os sistemas e idiomas ao mesmo tempo. É melhor
prometer pouco e provar cada plataforma antes de anunciá-la.

## Decisão

- **Linux na 0.1.0** (Ubuntu 26.04, Fedora 45 e Manjaro), instalado por script e com serviços
  `systemd` de usuário.
- Ordem das próximas plataformas e recursos, depois da transcrição de áudio no Telegram: **WSL2**
  oficial, **macOS** (script e `launchd`), coleta de **e-mail** e **agenda**. Windows nativo está
  fora.
- A leitura em voz (TTS) é opcional na instalação.
- **O projeto é em português**: código comentado, documentação, ADRs, commits, PRs, issues e o
  Portal. Uma versão em inglês pode ser decidida no futuro, sem data.
- Uma plataforma só é anunciada depois de provada numa instalação limpa.

## Consequências

- Quem usa macOS ou Windows nativo na 0.1.0 não tem garantia nenhuma.
- Contribuições em outro idioma podem ser aceitas, mas o texto final do projeto segue em português.
