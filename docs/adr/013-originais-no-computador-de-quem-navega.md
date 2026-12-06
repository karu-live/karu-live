# ADR 013: originais no computador de quem navega

- **Status:** aceito (06/12/2026)

## Contexto

O Portal pode rodar num servidor, mas PDFs e outros arquivos grandes ficam no disco de quem navega
e fora do cofre. O Portal precisa mostrá-los na área de leitura sem receber esses arquivos e sem dar
a um servidor remoto (ou a um site qualquer) a chance de ler o disco do usuário.

## Decisão

- `karu armazenamento` serve a pasta dos originais só em `127.0.0.1`, só leitura, com validação de
  `Host`, sem CORS e sem registrar caminhos.
- O Portal mostra o original num **quadro** (`iframe`) apontado para o servidor local. O navegador
  exibe o conteúdo, mas, pela regra de mesma origem, o JavaScript do Portal não consegue lê-lo.
  Permitir exibir não é permitir ler.
- O servidor só aceita ser exibido pelo Portal indicado em `--portal` (`frame-ancestors`). Sem a
  opção, nenhum site pode.
- O Portal testa se o servidor responde com um `fetch` em modo `no-cors`, sem ler a resposta. Se não
  responde, avisa que o arquivo está no computador do usuário.
- A CSP do Portal ganhou `connect-src` e `frame-src` só para `127.0.0.1:8787` e `localhost:8787`.
- A lista de pastas é HTML sem script, com nomes escapados e estilo por hash na CSP. Ocultos e
  destinos fora da pasta nunca aparecem.

## Consequências

- O que o usuário quiser acessar de qualquer lugar sobe para o servidor; o resto fica no
  computador e só abre nele.
- Um Portal comprometido consegue, no máximo, mostrar uma pasta ao usuário que já olha a tela. Não
  consegue copiar nomes nem conteúdo.
- A porta `8787` é fixa no Portal.
- Navegadores com regras de acesso à rede local mais estritas podem bloquear o quadro; nesse caso a
  pasta ainda abre por endereço direto numa nova aba.
