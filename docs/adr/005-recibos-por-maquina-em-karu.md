# ADR 005: recibos de escrita em `_karu/recibos/`, um arquivo por máquina

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

Toda escrita (da pessoa pelo Portal, da IA) deixa um recibo: quem, como, o quê, onde, quando e os
bytes de antes e de depois, para que o desfazer volte ao byte exato. O mesmo cofre pode rodar no
computador e no servidor. O critério: **o desfazer e o "quem fez o quê" precisam funcionar nos dois.**

## Opções consideradas

1. **Recibos só no estado local (`--estado`):** cada máquina só vê os próprios. Uma nota editada no
   servidor não poderia ser desfeita no computador. Reprovada.
2. **Um arquivo sincronizado único:** duas máquinas anexando ao mesmo arquivo gerariam conflito do
   sincronizador e recibos perdidos. Reprovada.
3. **Um arquivo por máquina, em `_karu/recibos/`:** cada máquina escreve só no seu; a leitura junta
   todos os que estiverem na pasta, por data. **Escolhida.**

## Decisão

- Os recibos ficam em `<cofre>/_karu/recibos/recibos-<máquina>.jsonl`. O identificador da máquina
  (16 caracteres hexadecimais aleatórios) fica no estado local, com permissão 0600, e nunca é
  sincronizado.
- A leitura junta todos os arquivos da pasta, ordenados por data.
- O desfazer é **colaborativo**: qualquer pessoa desfaz qualquer escrita (ADR 002). O desfazer vira
  um recibo com quem o fez. A IA nunca desfaz escrita de pessoa.
- Um desfazer só é possível se o arquivo estiver como a escrita o deixou (mesmo hash); se outra
  máquina já mexeu depois, a resposta é 409.

## Consequências

- Os recibos guardam o conteúdo das notas (antes e depois): ocupam espaço e não têm privacidade além
  da do cofre. A API nunca devolve o conteúdo, só quem, o quê, onde e quando.
- **Hoje os recibos ficam na máquina que escreveu.** A pasta `_karu/` (que também guarda
  credenciais) está no `.stignore` e não é sincronizada. Com uma única máquina escrevendo, nada se
  perde. Se uma segunda máquina passar a escrever, cada uma só verá e só desfará os seus recibos,
  até que se decida sincronizar `_karu/recibos/` (sem as credenciais).
- Com relógios diferentes, a ordem entre recibos de máquinas distintas pode divergir por segundos;
  dentro de cada máquina a ordem é a de gravação.
- Trocar de máquina sem copiar o identificador apenas cria um arquivo novo; nada se perde.
