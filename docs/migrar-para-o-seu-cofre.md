# Do cofre de exemplo para o cofre da sua família

Este caminho tem duas fases. Na primeira você experimenta sem risco, com o cofre fictício do casal
Ferreira. Na segunda cria o cofre de verdade e traz os seus documentos para ele.

## 1. Experimentar com o casal de exemplo

Siga a seção "Experimentar com o casal Ferreira" do [README](../README.md) e o
[roteiro de exemplo](roteiro-de-exemplo.md). O cofre do exemplo é uma **cópia descartável**: nada
dele vai para o seu cofre real. Quando terminar, apague a pasta copiada (`/tmp/exemplo-karu`, no
README).

## 2. Criar o seu cofre

```bash
.venv/bin/karu init ~/meu-cofre --pessoa usuario1:"Pessoa 1" --pessoa usuario2:"Pessoa 2"
```

Cada pessoa recebe um código de convite, mostrado uma vez. Veja o README ("Criar o primeiro cofre")
para o primeiro acesso.

## 3. Trazer os seus documentos com `importar_documentos.py`

O importador lê uma pasta sua (PDFs, textos, documentos), guarda uma cópia na pasta de
armazenamento e cria uma **ficha** de cada arquivo em `fontes/` do cofre. Ele **nunca** altera,
move nem apaga a pasta de origem.

1. **Simule primeiro.** Nada é copiado nem gravado:

   ```bash
   uv run python scripts/importar_documentos.py ~/Documentos \
       --cofre ~/meu-cofre --ambiente usuario1 --storage ~/karu-armazenamento \
       --estado ~/.local/state/karu --dry-run
   ```

   O relatório lista cada arquivo e a ficha que seria criada.

2. **Importe de verdade**: o mesmo comando, sem `--dry-run`. Para guardar o relatório, acrescente
   `--relatorio ~/importacao.md`. Para testar com poucos arquivos, `--limite 10`.

3. **Pode repetir.** Arquivos já importados são reconhecidos e ignorados, então rodar de novo só
   traz o que é novo.

4. **Cada ficha** nasce com o seu ambiente (`--ambiente`), com `origem: importacao` e com a
   seção `## Nas minhas palavras` vazia, que é sua. Cada importação deixa um recibo em
   `_karu/recibos/`.

A classificação por IA (`--classificar`, que cria notas, projetos e áreas a partir dos documentos)
é opcional, gasta dinheiro da sua chave e passa pelo teto de custo. Comece sem ela.

## O que foi testado

O caminho acima foi ensaiado com arquivos inventados (texto, Markdown e uma subpasta) num cofre
copiado do exemplo: a simulação não gravou nada, a importação criou as fichas e as cópias, a
segunda execução ignorou os três arquivos e a pasta de origem ficou intacta. **Não** foi ensaiado
aqui com PDFs, planilhas ou volumes grandes; faça a simulação antes e confira o relatório.
