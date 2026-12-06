# ADR 011: repositório público único, sem histórico anterior

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

O Karu foi desenvolvido primeiro em repositórios privados, com dados pessoais dos primeiros usuários
em notas, testes e histórico, e com material interno de coordenação. Um histórico que contém dados
pessoais não pode ser aberto, e limpá-lo reescreveria cada commit.

## Decisão

- O **GitHub público é a fonte oficial**: um repositório só, na organização do projeto.
- O **primeiro commit público é único**, feito a partir de uma árvore limpa, sem o histórico anterior
  e com autor `noreply`. O repositório privado anterior é arquivado.
- **Tudo que se versiona é público para sempre:** mensagens, PRs, ramos e dados de teste. Nenhum
  dado pessoal, caminho de máquina ou material interno entra.
- **Proteções antes do primeiro PR externo:** autenticação em dois fatores na organização, regras de
  ramo sem exceção para administradores, CI obrigatório, varredura de segredos, proteção contra push
  de segredos e Dependabot. A publicação é ato do mantenedor.
- Sem DCO. O `SECURITY.md` aceita relato privado, sem prazo de resposta prometido.
- **Decisões de arquitetura são públicas**, escritas em ADRs para leitor externo.
- O material de orquestração e os scripts pessoais do mantenedor ficam em `interno/`, dentro do
  clone local, fora do Git (`.gitignore`).
- Contribuições por PR são bem-vindas, sem prazo prometido de revisão.

## Consequências

- Não há `git blame` para o que veio do código antigo.
- Uma verificação automática (`scripts/verificar.sh`) barra material interno e dados pessoais antes
  do commit e no CI.
- Se algo sensível for publicado por engano, o procedimento é revogar a credencial, remover o
  conteúdo e tratar como vazado, e não apenas apagar um commit.
