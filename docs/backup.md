# Registro de backup para o `karu doctor`

O cofre da v2 não precisa ser um repositório Git. O diagnóstico não procura `.git`,
não executa Git e não busca snapshots em pastas da v1. Ele consulta o registro
publicado pela rotina de backup na pasta de estado configurada em `--estado`.

## Arquivo e formato

Um arquivo por cofre: `backup-<identificador>.json`, diretamente na pasta de estado.
O identificador são os primeiros 16 caracteres hexadecimais de SHA-256 do caminho
real absoluto do cofre, codificado em UTF-8 com `surrogateescape`, como no índice
de busca. A função pública que decide o caminho é:

```python
from pathlib import Path
from karu.doctor.backup import caminho_registro

arquivo = caminho_registro(Path("/caminho/do/cofre"), Path("/caminho/do/estado"))
```

A rotina de backup deve escrever JSON UTF-8 com estes três campos, sem campos extras:

```json
{
  "versao": 1,
  "iniciado_em": "2026-11-22T12:00:00Z",
  "ultimo_sucesso_em": null
}
```

- `versao`: inteiro `1`.
- `iniciado_em`: início do acompanhamento da rotina, com data, hora e fuso ISO 8601.
  Deve nascer na configuração ou primeira execução, mesmo que o backup falhe.
  Preserve essa data nas execuções seguintes; não reinicie a janela após uma falha.
- `ultimo_sucesso_em`: `null` até a primeira conclusão bem-sucedida; depois, a data,
  hora e fuso dessa conclusão. Não pode preceder `iniciado_em` nem estar no futuro.
  Para importar um sucesso anterior, registre um início não posterior a ele.

Ao concluir um backup, atualize somente `ultimo_sucesso_em`. Em uma falha, preserve
o último sucesso, como o `ULTIMO_OK` da v1. O mtime do arquivo não é evidência de
backup: uma tentativa que falhou pode ter acabado de atualizar esse mtime.

“Sucesso” significa que a rotina concluiu suas cópias e verificações do cofre e do
estado correspondentes. Não marque sucesso apenas porque o processo começou.
A política 3-2-1 e a verificação das cópias pertencem à rotina de backup; o `doctor`
informa a cadência registrada e não certifica a restauração ou a existência das
três cópias.

Publique por substituição atômica: grave um temporário na mesma pasta, sincronize-o
e renomeie-o sobre o registro. Use pasta com permissão 700 e arquivo 600. Não use
symlinks, FIFO, diretórios ou arquivos maiores que 4 KiB como registro. Não inclua
chaves, tokens, nomes de snapshots, caminhos de armazenamento nem conteúdo de notas.

O caminho do registro identifica o cofre e evita que um backup de outro cofre,
usando a mesma pasta de estado, seja considerado válido. Se mover o cofre, a
rotina precisa publicar o registro para o novo caminho.

## O que aparece no diagnóstico

| Situação | Resultado |
|---|---|
| Registro ausente | Aviso: ainda não há registro; configure a publicação para conferir a cadência. |
| Sem sucesso, início há até 36 h | Aviso: primeira execução ainda pendente. |
| Sem sucesso, início há mais de 36 h | Aviso de “primeira noite sem backup”. |
| Último sucesso há até 36 h | OK: há um backup registrado nas últimas 36 h. |
| Último sucesso há mais de 36 h | Aviso de cadência, com data UTC do último sucesso. |
| Registro ilegível, inválido ou com datas futuras | Aviso para conferir formato, datas e acesso, sem mostrar seu conteúdo. |

O limite é exato, sem arredondar a idade: o aviso de atraso só começa depois de
36 h. Fusos são normalizados para UTC. Avisos de backup não tornam o código de
saída diferente de zero; outros erros do diagnóstico continuam podendo fazê-lo.

Sem registro não existe uma data confiável para contar a primeira noite. O
`doctor` não usa idade do diretório, mtime, Git ou a hora da primeira consulta
como substitutos. Ele continua informando a ausência do registro, sem inventar
um atraso. Por isso a publicação inicial com `ultimo_sucesso_em: null` faz parte
do contrato da rotina de backup.

O `doctor` só lê: não cria registro, não muda os horários, não dispara backup,
não conserta nada e não envia avisos por Telegram. Este pacote define o contrato
do produtor; não instala nem agenda uma rotina de backup.
