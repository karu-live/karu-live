# ADR 002: colaborativo por padrão, sem privacidade entre membros do cofre

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

O público do Karu são pessoas que já dividem a vida: casais, famílias e grupos de até 5 pessoas.
Esconder notas de uma pessoa da outra dentro do mesmo cofre exigiria um modelo de permissões
complexo, e o usuário esperado não quer isso: ele quer uma lista de compras, um projeto de viagem e
uma base de conhecimento que todos enxerguem.

## Decisão

- **Todos os membros veem todo o cofre**, inclusive os ambientes uns dos outros. Os ambientes
  organizam e atribuem; não escondem.
- O **login** identifica a pessoa para **registrar a autoria** (quem fez o quê) e para **barrar quem
  é de fora**. Ele não cria privacidade entre membros.
- Quem busca isolamento total entre pessoas deve usar **cofres separados**, cada um com a sua
  instalação.
- Consequência direta no desfazer: qualquer pessoa pode desfazer qualquer escrita (ver ADR 005).
- O que a IA devolve também é visível a todos. As propostas feitas por uma pessoa aparecem para os
  demais, mas **cada pessoa aprova as suas** (ver ADR 007).

## Consequências

- Não há filtro por dono nas buscas, no mapa de conexões nem na Jardinagem.
- O projeto não promete confidencialidade entre os membros de um cofre, e a documentação diz isso
  com todas as letras.
- Se um dia for necessária privacidade por ambiente, será uma mudança grande de arquitetura e terá
  ADR próprio. Não é um recurso a ser acrescentado aos poucos.
