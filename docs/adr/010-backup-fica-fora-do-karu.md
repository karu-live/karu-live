# ADR 010: o backup é do usuário; o Karu só avisa

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

O cofre é de quem o usa, e cada instalação tem necessidades diferentes de armazenamento, de
credenciais e de custo. Uma rotina de backup embutida obrigaria o projeto a escolher destinos, guardar
credenciais de terceiros e responder por restaurações.

## Decisão

- **O Karu não faz backup.** O usuário escolhe a ferramenta e o destino.
- O `karu doctor` (somente leitura) **avisa** quando não há registro recente de backup. A rotina de
  backup do usuário publica um pequeno registro (formato em `docs/backup.md`), e o diagnóstico
  confere se ele existe e se está em dia.
- O cofre **não precisa ser um repositório Git**, e o diagnóstico não depende de Git.
- O que o usuário deve proteger: o cofre (inclusive `_karu/`) e, separadamente, as credenciais e a
  chave do provedor de IA, que ficam fora do cofre.

## Consequências

- O projeto não carrega credenciais de nuvem nem decide onde ficam os dados do usuário.
- Quem não configura backup recebe o aviso, mas continua usando o Karu.
- A documentação precisa explicar com clareza o que entra no backup e como restaurar.
