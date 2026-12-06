# Como contribuir com o Karu

Obrigado pelo interesse. Contribuições por PR são bem-vindas. Este é um projeto mantido em tempo
parcial: não prometemos prazo de resposta, mas todo PR é lido.

## Antes de começar

- Abra uma issue para conversar sobre mudanças grandes antes de escrever código.
- Leia `docs/guia-de-quem-colabora.md`, `docs/glossario.md` e os ADRs em `docs/adr/`.
- O projeto é em **português**: código comentado, documentação, commits, PRs e issues.

## Preparar o ambiente

Python 3.12 com `uv`, Node.js 22 para o Portal. Veja o README para os comandos.

## Fluxo

1. Faça um fork e crie um ramo (`git switch -c correcao/nome-curto`).
2. Faça commits pequenos, com mensagem que explique o porquê.
3. Rode `scripts/verificar.sh`; ele precisa passar.
4. Abra o PR e preencha o modelo: o que mudou, como testou e o que **não** testou.
5. O CI roda o mesmo script. Só o mantenedor mescla.

## O que não pode entrar

- Dados pessoais: nomes reais, e-mails, telefones, trechos de cofre real, caminhos de máquina. Use
  personagens inventados.
- Segredos, chaves e tokens.
- Mudança que enfraqueça uma garantia de segurança (ADRs 003 e 004) sem ADR novo.

## Testes

Todo comportamento novo tem teste. Os testes não usam rede nem cofre real.

## Segurança

Falhas de segurança não vão em issue pública. Veja `SECURITY.md`.


## Conduta

Ao participar, você concorda com o [Código de Conduta](CODE_OF_CONDUCT.md).
