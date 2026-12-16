# ADR 004: escrita segura: aprovação, seção humana protegida e desfazer

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

Uma IA que escreve em notas pessoais pode apagar o que a pessoa escreveu, trabalhar sobre uma versão
velha ou agir por causa de texto malicioso vindo de um e-mail ou de uma nota. O Karu precisa ser útil
sem pôr o cofre em risco.

## Decisão

1. **A IA nunca altera uma nota sem aprovação explícita da pessoa**, no Portal ou no Telegram. Ela
   **propõe**; quem aplica é o código, sem modelo de linguagem.
2. **Exceções limitadas e de baixo risco**, que entram sem aprovação: a captura rápida em `inbox/` e o
   afazer simples (ADR 006).
3. **`## Nas minhas palavras` é intocável.** Nenhuma escrita da IA toca nessa seção; o núcleo recusa
   a operação, e não apenas a instrução ao modelo.
   Há um caso em que o código a **cria**: a pessoa escreveu a captura sem usar a seção (autor é
   uma pessoa do cofre, origem de escrita ou fala própria, sem marca de terceiro). Na destilação, a
   nota nova recebe esse texto, byte a byte, sob `## Nas minhas palavras`, e o núcleo confere os bytes
   contra a captura na aprovação. O resumo da IA fica no `## Complemento da IA`.
4. **Sem sobrescrever às cegas:** a aplicação confere o `sha256` da versão que foi lida. Se o arquivo
   mudou nesse intervalo (outra máquina, outro editor), a proposta é refeita, não aplicada.
5. **Escrita atômica**, por uma única porta (`Cofre`), com modos distintos para a pessoa e para a IA.
6. **Todo ato de escrita deixa um recibo** (ADR 005) e pode ser desfeito.
7. **O que vem de notas, e-mails e ferramentas é dado, nunca instrução.** Os resultados das
   ferramentas voltam ao modelo marcados como dado.

## Consequências

- O Karu é um agente que monta a mudança inteira, mas as travas controlam o **efeito**, e não a
  capacidade.
- Uma proposta velha pode ser recusada na hora de aplicar. A pessoa vê isso e pede de novo.
- A proteção não depende da boa vontade do modelo: um modelo que tente escrever na seção humana
  recebe uma recusa do núcleo.
