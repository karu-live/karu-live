/**
 * Microcopy do Portal, na voz do Karu.
 *
 * Voz da marca (`brand-identity/modules/50_voice-tone.md`): Sábio + Cuidador, informal com
 * elegância, curto e claro, sem gírias. **Karu é nome próprio invariável** (sem artigo) e o 🦜 é a
 * assinatura. Nunca: "desista", "não dá", "difícil demais", "não vai dar certo".
 *
 * Este módulo é a única fonte dos textos de tela. Componentes e telas leem daqui; nada de string de
 * voz solta no meio do código.
 */

/** O que está sendo arquivado: muda o texto do botão, da confirmação e do aviso. */
export type TipoArquivavel = "nota" | "projeto" | "area";

/** `<ambiente>/projetos/...md` é projeto e `<ambiente>/areas/...md` é área; o resto é nota. */
export function tipoParaArquivar(caminho: string): TipoArquivavel {
  const m = /^[^/]+\/(projetos|areas)\/.+\.md$/.exec(caminho);
  return m === null ? "nota" : m[1] === "projetos" ? "projeto" : "area";
}

export const VOZ = {
  sobreTitulo: "Sobre Karu",
  sobreEntrada: "Sobre Karu — guia de uso e propósito",
  sobreCabecalho: "O que é Karu",
  sobreTexto: `
> **Um segundo cérebro colaborativo que cresce com você, nunca por você.**

Oi! Eu sou Karu, uma arara curiosa que gosta de guardar o que importa para você. Este é o seu guia de entrada, e não precisa decorar nada: comece por uma ideia, um recado ou um link que você não quer esquecer. Aos poucos, o que você registra vira um acervo que dá para reler, buscar e conectar.

> *Karu não é uma âncora. É uma asa.*

## 1. O que é Karu

Karu é um **segundo cérebro colaborativo e conversacional**. Você escreve ou manda um áudio. A captura entra no acervo, onde pode virar uma nota, uma fonte ou um registro. No mesmo cofre, você acompanha projetos e tarefas.

Eu sou um parceiro de pensamento, com jeito de **Sábio** e alma de **Cuidador**: ajudo você a achar e organizar o que já guardou, e nunca penso no seu lugar.

Uma ideia costuma começar num lugar e fazer sentido em outro. O link que você guardou hoje pode ajudar num projeto daqui a meses. As conexões deixam essa ideia ao alcance quando você precisar dela.

- **Conversacional.** Comece com texto ou voz.
- **Colaborativo.** Funciona para uma pessoa e cresce com o grupo.
- **Soberano.** O código é aberto e o cofre guarda seus dados.
- **Autoral.** A IA ajuda a perceber conexões. A conclusão fica com você.

## 2. A que se propõe

Karu ajuda a transformar conversas e anotações soltas num acervo que cresce com você.

1. **Guardar com facilidade.** Anote quando a ideia surgir, no celular ou no computador.
2. **Tornar o conhecimento navegável.** Busque, releia e conecte o que guardou.
3. **Trabalhar com a IA como colega.** Confira as propostas e decida quais mudanças entram no cofre.
4. **Estimular a autoria.** Registre o que entendeu com as suas palavras. Use o complemento da IA para explorar novas relações.

O que eu **não** quero ser: a cola da prova, um chefe, um bisbilhoteiro ou um robô genérico. Se der trabalho anotar, você não anota; então a regra de ouro é simples: **tudo o que vier à cabeça, jogue no chat.** Eu cuido do resto, com carinho.

## 3. Como ajuda você, individualmente

- **Memória consultável.** Receitas, links e ideias ficam disponíveis para buscar depois.
- **Organização pessoal.** Veja em **A Fazer** o que está pendente e os prazos de seus projetos.
- **Conversa com o acervo.** Peça ajuda para localizar uma ideia e abra as notas citadas para conferir.
- **Pensamento autoral.** Releia uma nota e pergunte quais conexões valem explorar.

## 4. Como ajuda vocês, em grupo

Um casal, uma família ou uma equipe pequena pode cultivar o mesmo acervo. Cada pessoa tem seu ambiente e o grupo tem um ambiente compartilhado. As pessoas do cofre podem consultar as notas de todos os ambientes. A autoria mostra quem registrou cada contribuição.

- Guarde uma referência para um projeto compartilhado.
- Veja as tarefas do grupo e combine quem cuida de cada uma.
- Conecte o que você aprendeu a uma nota já escrita por outra pessoa.

## 5. Por onde falar com Karu

| Canal | Como usar | Bom para |
| --- | --- | --- |
| **Portal** | Escreva na conversa, crie uma nota ou abra a Caixa de Entrada | Perguntar, organizar capturas e consultar o acervo |
| **Telegram** | Envie texto, link, áudio, foto, documento ou uma mensagem recebida | Capturar no celular e ver as tarefas do dia |
| **E-mail** | Confira o endereço com \`/email\` no Telegram, quando o recurso estiver configurado | Guardar artigos, links e mensagens |

No Portal, a busca encontra texto dentro das notas e o **Mapa de Conexões** mostra como elas se ligam.

## 6. Comece devagar

### Guarde uma coisa só

Mande uma ideia, um link ou um recado. Você pode voltar à captura na **Caixa de Entrada** e conferir a proposta de organização.

### Deixe o dia a dia entrar

Anote um afazer assim que ele surgir. Depois, abra **A Fazer** para acompanhar o que está pendente.

### Nomeie suas áreas

Uma **área** é uma responsabilidade ou um interesse contínuo. Saúde, Casa e Estudos são exemplos. Abra uma área quando quiser dar a ela um lugar no seu acervo.

### Transforme intenção em projetos

Um **projeto** tem objetivo e fim. Correr 10 km, reformar a cozinha ou aprender uma música são exemplos. Ao terminar, você pode arquivar a ficha e voltar a consultá-la quando quiser.

### Deixe as notas conectarem as ideias

Uma **nota** guarda um aprendizado com as suas palavras. Uma **fonte** guarda o material consultado. Um **registro** guarda o que aconteceu, com a data. Você pode vincular os três a uma área ou a um projeto.

| O que você tem | Onde consultar |
| --- | --- |
| Afazer rápido | **A Fazer** |
| Tarefa de um projeto | Ficha do projeto e painel **A Fazer** |
| Artigo, vídeo ou PDF | Fonte |
| Aprendizado que quer reutilizar | Nota |
| Acontecimento que quer lembrar | Registro |

## 7. Passo a passo simulado — uma área, um projeto e suas notas

### Crie a área Saúde

No Portal, clique em **Criar**, selecione **Área** e dê o título **Saúde**. Em **Nas minhas palavras**, anote o que quer cuidar, como sono, alimentação e exercício.

### Crie o projeto Corrida

Clique em **Criar** de novo e selecione **Projeto**. Registre o objetivo **Correr 10 km em três meses** e vincule a ficha à área **Saúde**. Em **A Fazer**, adicione as primeiras ações e escolha o projeto como destino.

- Comprar tênis de corrida até sexta.
- Montar um plano de treino.
- Fazer uma primeira corrida leve e registrar como foi.

### Registre o aprendizado

Ao testar um ritmo confortável, escreva uma nota chamada **Correr devagar ajuda a ir mais longe**. Conte o que percebeu com as suas palavras e ligue a nota ao projeto.

> Correr devagar, conseguindo conversar, me ajudou a manter o ritmo. Eu começava rápido e cansava cedo.

Se um artigo ajudou, guarde a referência como fonte. Quando quiser recuperar o que aconteceu num treino específico, crie um registro datado.

Abra **Reconciliar Vínculos** para ver notas que citam uma área ou um projeto e ainda precisam ser listadas na ficha. Você pode adicionar o vínculo, descartá-lo ou restaurar um descarte. Para enriquecer uma nota, peça ao Karu na conversa e confira a proposta na Caixa de Entrada.

## 8. Tarefas dentro de uma área e de um projeto

Em **[A Fazer](#/tarefas)**, use a barra de tarefa rápida ou abra o painel **?**. Você pode escolher o destino, como uma área ou um projeto, ou manter **Auto**. Se houver prazo, escreva a data junto da tarefa.

Se estiver escrevendo direto no Markdown da ficha, marque uma tarefa pendente com \`- [ ]\` e acrescente o prazo com \`📅 AAAA-MM-DD\`.

- **No Portal**, marque a caixa ao lado da tarefa para concluir.
- **No Telegram**, use \`/hoje\` para ver o dia e \`/hoje N\` para ver os próximos N dias. Use \`/feito\` com o número do item para concluir.
- **Para perguntar à IA no Telegram**, comece com \`/pergunta\` ou \`?\` seguido da pergunta.

## 9. O dia a dia — afazeres rápidos e lembretes

De manhã, veja as tarefas em **A Fazer** ou consulte \`/hoje\` no Telegram. Ao longo do dia, capture o que surgir e registre os prazos que já conhece.

- “Comprar detergente.”
- “Trocar o filtro de água até sexta.”
- “Testar o tênis antes do treino, no projeto Corrida.”

Ao concluir, marque a tarefa. Se o prazo mudou, abra a ficha ou lista de origem e atualize a data. Quando quiser retomar uma ideia, busque a nota ou a captura que guardou.

## 10. Os métodos por baixo do capô — CODE, PARA e Zettelkasten

### CODE — da captura à criação

| Etapa | O que fazer |
| --- | --- |
| **Capturar** | Guardar o que vale lembrar |
| **Organizar** | Dar um lugar ao que você guardou |
| **Destilar** | Extrair o essencial e escrever o que entendeu |
| **Expressar** | Usar o que aprendeu num texto, decisão ou projeto |

Um registro do dia já pode ter valor na captura. Uma nota que reúne o que você aprendeu pode passar por todas as etapas.

### PARA — organizar pela ação

**Projetos** têm um objetivo com fim. **Áreas** reúnem responsabilidades contínuas. **Recursos** são insumos de consulta, como notas e fontes. O **Arquivo** guarda o que já terminou e você ainda quer poder consultar.

### Zettelkasten — uma ideia por nota

Registre acontecimentos, guarde referências externas e escreva suas conclusões em notas ligadas entre si. Use **Nas minhas palavras** para formular o que você entendeu e **Complemento da IA** para reunir as sugestões que decidiu aproveitar.

PARA ajuda a escolher onde cada coisa mora. CODE orienta o caminho da captura à criação. Zettelkasten ajuda a transformar ideias soltas em conhecimento que você consegue revisitar.

## 11. Comece por uma nota

Pense numa coisa pequena que quer lembrar. Crie uma nota no Portal ou mande uma mensagem no Telegram. Você pode dar nome e conectar depois.

> **"Oi! Eu sou Karu. Vamos começar do jeito fácil: joga aqui o que você não quer esquecer."**

Escreva ou mande um áudio. O resto, a gente organiza junto.

**Cresce com você, não por você.** 🦜
`,
  editarArquivar: "🗑️ Arquivar",
  audioPendente: "Item pendente: ",
  audioFeito: "Item concluído: ",
  audioNota: "Nota",
  arquivoPessoa: "usuário",
  audioOuvir: "Ouvir esta nota em voz alta com Karu",
  audioParar: "Parar leitura em voz alta",
  audioPlayer: "Player de Leitura em Voz Alta",
  audioTitulo: "Karu Leitor de Bolso",
  audioPronto: "Pronto para ler",
  audioAguarde: (segundos: number) => segundos > 0 ? `Aguarde ${segundos} s para retomar.` : "Já pode retomar a leitura.",
  audioPrivacidade: "Na voz neural, envio o texto a um serviço externo para ler em voz alta.",
  audioEscolher: "Arraste para escolher o parágrafo",
  audioAnterior: "Parágrafo anterior",
  audioProximo: "Próximo parágrafo",
  audioPausa: "Pausar / Retomar",
  audioVelocidade: "Velocidade de leitura",
  audioEncerrar: "Encerrar leitura",
  audioSemTexto: "Nenhum texto legível encontrado nesta nota.",
  audioConcluidaSucesso: "✅ Leitura concluída com sucesso!",
  audioConcluida: "✅ Leitura concluída!",
  audioIndisponivel: "🔇 Voz do Karu indisponível agora (sem internet ou sem voz em português neste aparelho).",
  audioArtista: "Karu AI • Segundo Cérebro Familiar",
  audioAlbum: "Acervo ak3",
  audioTaxa: (taxa: number): string => `Velocidade de leitura: ${taxa}x`,
  arvoreInativo: "inativo",
  notaDesativar: "Desativar: sai do \"a fazer\" e continua na lateral",
  notaReativar: "Reativar: volta a mandar tarefas para o \"a fazer\"",
  notaDesativando: (nome: string): string => `Desativando "${nome}"...`,
  notaReativando: (nome: string): string => `Reativando "${nome}"...`,
  notaDesativada: (nome: string): string => `"${nome}" desativado. As tarefas dele saíram do "a fazer".`,
  notaReativada: (nome: string): string => `"${nome}" reativado. As tarefas dele voltaram ao "a fazer".`,
  notaEstadoFalha: "Não consegui mudar o estado agora.",
  notaEstadoErro: (erro: string): string => `❌ Erro ao mudar o estado: ${erro}`,
  notaArquivar: (tipo: TipoArquivavel = "nota"): string => {
    if (tipo === "projeto") {
      return "Arquivar este projeto: sai da lateral e do \"a fazer\" e vai para a pasta \"arquivo/\" (nada é apagado)";
    }
    if (tipo === "area") {
      return "Arquivar esta área: sai da lateral e do \"a fazer\" e vai para a pasta \"arquivo/\" (nada é apagado)";
    }
    return "Arquivar esta nota no acervo histórico (sair da visualização)";
  },
  notaArquivarConfirmar: (nome: string, pessoa: string, tipo: TipoArquivavel = "nota", ambiente = ""): string => {
    if (tipo === "projeto" || tipo === "area") {
      const projeto = tipo === "projeto";
      const pasta = `arquivo/${ambiente === "" ? "<ambiente>" : ambiente}/${projeto ? "projetos" : "areas"}/`;
      return `Deseja realmente arquivar ${projeto ? "o projeto" : "a área"} "${nome}"?\n\n` +
        `• ${projeto ? "Ele sairá" : "Ela sairá"} da lateral e do "a fazer".\n` +
        `• O arquivo será movido com segurança para "${pasta}".\n` +
        `• Nada é apagado: o ${pessoa} consegue recuperá-${projeto ? "lo" : "la"} de lá.\n` +
        `• Para só pausar, use o botão ⏸️ (desativar): ${projeto ? "ele" : "ela"} continua na lateral.`;
    }
    return `Deseja realmente arquivar a nota "${nome}"?\n\n` +
      `• Ela sairá da árvore lateral ativa e das buscas cotidianas.\n` +
      `• O arquivo será movido com segurança para a pasta "arquivo/" do cofre.\n` +
      `• Nada é apagado: o ${pessoa} consegue recuperá-la de lá.`;
  },
  notaArquivando: (nome: string): string => `Arquivando "${nome}"...`,
  notaArquivada: (nome: string, tipo: TipoArquivavel = "nota"): string =>
    `🗑️ ${tipo === "projeto" ? "Projeto" : tipo === "area" ? "Área" : "Nota"} "${nome}" arquivad${tipo === "projeto" ? "o" : "a"} com sucesso!`,
  notaArquivarFalha: "Falha ao arquivar nota",
  notaArquivarErro: (erro: string): string => `❌ Erro ao arquivar nota: ${erro}`,
  /** Marca */
  nome: "Karu",
  assinatura: "🦜",
  lema: "Cresce com você, não por você.",

  /** Barra lateral */
  buscaRotulo: "Pesquisar notas",
  /* O filtro da barra lateral: filtra a árvore pelo nome do arquivo/pasta, na hora, sem ir ao
     servidor — diferente da busca de cima, que procura DENTRO das notas. */
  filtroArvoreRotulo: "Filtrar arquivos e pastas",
  filtroArvorePlaceholder: "Arquivo",
  filtroArvoreLimpar: "Limpar o filtro",
  filtroArvoreVazioTitulo: "Nada com esse nome",
  filtroArvoreVazioTexto: "Tente outro pedaço do nome do arquivo ou da pasta.",
  sincronizarRotulo: "Atualizar o painel lateral",
  recolherPastas: "Recolher todas as pastas",
  expandirPastas: "Expandir todas as pastas",
  recolherLateral: "Recolher a barra lateral",
  expandirLateral: "Mostrar a barra lateral",
  ajustarLateral: "Ajustar a largura da barra lateral",
  ferramentasRotulo: "Ferramentas",
  ferramentaTarefas: "A Fazer",
  inboxTitulo: "Caixa de Entrada",
  inboxTituloPainel: "Caixa de Entrada do Cofre",
  inboxDescricao: "Ponto de entrada de pensamentos, sínteses e capturas rápidas. Use a IA soberana do Karu para destilar e rotear para os lares canônicos.",
  inboxOrganizarTudo: "Destilar Caixa de Entrada com Karu AI",
  inboxVisualizar: "👁️ Visualizar",
  inboxEditar: "✏️ Editar",
  inboxSalvar: "Salvar",
  inboxCancelar: "Cancelar",
  inboxEditada: "Rascunho atualizado.",
  inboxDescartar: "🗑️ Descartar",
  inboxConfirmarDescartar: "Deseja realmente descartar este rascunho? Ele será movido para o arquivo e nenhuma nota será criada nas pastas ativas.",
  inboxDescartada: "Rascunho movido para o arquivo.",
  inboxArquivada: "Captura já aprovada e agora arquivada.",
  inboxVazioTitulo: "Sua Caixa de Entrada está em dia!",
  inboxVazioTexto: "Nenhum rascunho ou pensamento pendente de destilação no cofre neste momento.",
  inboxAprovada: "Proposta aprovada. Você pode desfazer esta mudança.",
  inboxEditarDestino: "Destino",
  inboxEditarConteudo: "Depois",
  inboxPropostaEditada: "Proposta atualizada. Confira antes de aprovar.",
  inboxVozHumanaIntocavel: "Esse trecho é da pessoa. Mantenha 'Nas minhas palavras' como veio da captura.",
  inboxEdicaoFalhou: "Não consegui salvar a proposta. Confira o destino e o conteúdo.",
  inboxModeloIndisponivel: "O modelo não respondeu agora (rede ou serviço). Tente de novo em instantes.",
  inboxArquivamentoPendente: "Proposta aprovada, mas a captura ainda não foi arquivada. Organize a captura novamente para concluir.",
  inboxRecusada: "Proposta recusada. Nada foi aplicado.",
  inboxDesfazer: "Desfazer mudança",
  inboxDesfeita: "Mudança desfeita.",
  inboxFalhaLista: "Não consegui carregar a caixa de entrada agora. Tente atualizar.",
  inboxFalhaAcao: "Não consegui concluir esta ação. Confira a proposta e tente de novo.",
  inboxSemProposta: "Nenhuma proposta foi criada nesta rodada. Confira a captura ou tente novamente.",
  inboxFalhaPropostas: "Não consegui carregar as propostas agora. As capturas continuam disponíveis.",
  inboxFalhaMotivo: "Não consegui preparar a proposta:",
  inboxOrganizandoTudo: "Karu AI está analisando os rascunhos...",
  ferramentaMapa: "Mapa de Conexões",
  inboxAnaliseDescricao: "Identificando lares canônicos (notas, projetos, áreas), tarefas de ação, conexões semânticas e estruturando propostas soberanas.",
  inboxOrganizandoBotao: "⏳ Analisando com Karu AI...",
  ferramentaVinculos: "Reconciliar Vínculos",
  ferramentaFontes: "Fontes",
  fontesTitulo: "Fontes",
  fontesDescricao:
    "Documentos, links e arquivos que você guardou. Os mais novos aparecem primeiro.",
  fontesCarregando: "Carregando as fontes…",
  fontesAtualizar: "Atualizar",
  fontesVazioTitulo: "Nenhuma fonte guardada ainda",
  fontesVazioTexto:
    "Quando você mandar um documento pelo Telegram ou guardar um link, a ficha dele aparece aqui.",
  fontesFalha: "Não consegui carregar as fontes agora. Tente atualizar.",
  fontesSemData: "sem data",
  fontesLimite: "Mostrando as mais novas. Para achar uma mais antiga, use a busca.",
  vinculosTitulo: "Reconciliar Vínculos",
  vinculosVoltaTitulo: "🔗 Reconciliar Vínculos de Volta",
  vinculosDescricaoInicio: "Notas que apontam para áreas ou projetos ativos por ",
  vinculosDescricaoFim: ", mas ainda não estão listadas na seção canônica.",
  vinculosAtualizar: "🔄 Atualizar",
  vinculosCarregando: "Carregando relatório de reconciliação de vínculos...",
  vinculosVazio: "Todos os vínculos estão em dia!",
  vinculosVazioDescricao: "Nenhuma área ou projeto possui notas pendentes de listagem de volta no acervo.",
  vinculosTipoArea: "🏷️ Área",
  vinculosTipoProjeto: "🎯 Projeto",
  vinculosArquivo: "Arquivo: ",
  vinculosSecao: " | Seção: ",
  vinculosPendencias: "Notas que citam este alvo e não estão listadas:",
  vinculosAdicionar: "➕ Adicionar",
  vinculosAdicionarTodos: (total: number) => `⚡ Adicionar todos (${total})`,
  vinculosConfirmarTodos: (total: number, titulo: string) =>
    `Deseja adicionar todos os ${total} vínculos de volta para "${titulo}"?`,
  vinculosAdicionando: "Adicionando...",
  vinculosDescartar: "🗑️ Descartar",
  vinculosConfirmarDescartar: "Não sugerir mais este vínculo?",
  vinculosDescartando: "Descartando...",
  vinculosDescartados: (total: number) => `🗑️ Descartados (${total})`,
  vinculosDescartadosAbrir: "Abra para carregar os vínculos descartados.",
  vinculosDescartadosCarregando: "Carregando descartados...",
  vinculosDescartadosVazio: "Nenhum vínculo descartado.",
  vinculosDescartadosErro: "Não consegui carregar os descartados. Feche e abra a lista para tentar de novo.",
  vinculosRestaurar: "↩️ Restaurar",
  vinculosRestaurando: "Restaurando...",
  vinculosDesfazer: "Desfazer",
  vinculosDesfazendo: "Desfazendo...",
  vinculosGravado: (caminho: string) => `Nota vinculada a ${caminho}.`,
  vinculosErroCarregar: "Não consegui carregar a reconciliação. Use Atualizar para tentar de novo.",
  vinculosErroAcao: "Não consegui concluir esta ação. Atualize a lista e tente de novo.",
  arvoreRotulo: "Árvore do cofre",
  conversasRotulo: "Ver as conversas",
  conversasBotao: "Conversas",
  conversas: "Conversas",

  /** Barra de controle */
  temaEscuroRotulo: "Usar o tema escuro",
  temaClaroRotulo: "Usar o tema claro",
  historicoVoltar: "Voltar à nota anterior",
  historicoAvancar: "Avançar para a próxima nota",
  trilhaRotulo: "Caminho da nota",
  trilhaRaiz: "Início",
  buscaGlobalRotulo: "Pesquisar no cofre",
  buscaGlobalPlaceholder: "Pesquisar notas…",
  pessoaRotulo: "Pessoa",
  pessoaMenuRotulo: "Abrir o menu da pessoa",
  sair: "Sair",
  voltarSite: "Voltar ao site do Karu",

  /** Busca */
  buscaTodos: "Todos",
  buscaDica: "Digite para procurar nas suas notas.",
  buscaProcurando: "Procurando…",
  buscaVazioTitulo: "Nada por aqui",
  buscaVazioTexto: "Tente outras palavras ou tire um filtro.",
  buscaAmbienteRotulo: "Filtrar por ambiente",
  buscaTipoRotulo: "Filtrar por tipo",
  buscaResultadosRotulo: "Resultados da busca",
  buscaVoltar: "Voltar",
  buscaAtalho: "Pesquisar (atalho: barra ou Ctrl K)",
  tipoBusca: {
    nota: "Nota",
    projeto: "Projeto",
    area: "Área",
    fonte: "Fonte",
    tarefas: "Tarefas",
  },

  /** Telegram (menu da pessoa) */
  telegramMenu: "Telegram",
  telegramTitulo: "Conversar pelo Telegram",
  telegramCarregando: "Conferindo o vínculo…",
  telegramSemVinculoTitulo: "Karu no Telegram",
  telegramSemVinculoTexto:
    "Ligue esta conversa à sua conta. Depois é só falar com Karu por lá — sem abrir o Portal.",
  telegramPasso1: "Gere um código aqui.",
  telegramPasso2: "No Telegram, mande à conversa do Karu:",
  telegramPasso3: "Pronto: a conversa fica ligada a você.",
  telegramGerar: "Gerar código",
  telegramGerando: "Gerando…",
  telegramCodigoTitulo: "Mande este código à conversa do Karu:",
  telegramInstrucao: "/vincular",
  telegramRestam: "Expira em",
  telegramExpirou: "Esse código expirou. Gere outro.",
  telegramGerarOutro: "Gerar outro",
  telegramCopiar: "Copiar",
  telegramCopiado: "Copiado",
  telegramVinculadoTitulo: "Vinculado",
  telegramVinculadoTexto: "Você já fala com Karu pelo Telegram.",
  telegramDesvincular: "Desvincular",
  telegramDesvincularTitulo: "Soltar esta conversa do Telegram?",
  telegramDesvincularTexto:
    "Karu para de responder nesta conversa até você vincular de novo.",
  telegramDesvincularConfirmar: "Sim, desvincular",
  telegramDesvinculando: "Desvinculando…",
  telegramCancelar: "Cancelar",
  telegramTentarDeNovo: "Tentar de novo",
  telegramFechar: "Fechar",
  telegramCodigoRotulo: "Código para o Telegram",

  /** Barra do Karu (rodapé) — chega junto com a porta de escrita */
  barraKaruPlaceholder: "Pergunte algo ao Karu…",
  barraKaruEnviar: "Enviar a mensagem",
  barraKaruSelo: "Em breve",
  barraKaruAviso: "Esta barra ganha voz numa próxima versão.",
  barraKaruParar: "Parar",
  barraKaruPensando: "Karu está pensando…",

  /** Conversa com o Karu */
  conversaTitulo: "Conversa",
  conversaMenu: "Conversas",
  conversaNova: "Nova conversa",
  conversaArquivar: "Arquivar conversa",
  conversaArquivarTitulo: "Arquivar esta conversa?",
  conversaArquivarConfirmar: "Arquivar",
  conversaArquivarCancelar: "Cancelar",
  conversaArquivadas: "Arquivadas",
  conversaAtivas: "Ativas",
  conversaArquivadasVazio: "Nenhuma conversa arquivada.",
  conversaBuscaVazia: "Não achei conversas com esse termo.",
  conversaRestaurar: "Restaurar",
  conversaRenomear: "Renomear conversa",
  conversaNovoTitulo: "Novo título",
  conversaSalvarTitulo: "Salvar",
  conversaErroRenomear: "Não consegui salvar o título. Tente novamente.",
  conversaSistema: "Sistema",
  conversaErroDesfazer: "Não consegui desfazer. Confira se o arquivo mudou.",
  conversaListaRotulo: "Suas conversas",
  conversaVaziaTitulo: "Nenhuma conversa ainda",
  conversaVaziaTexto: "Comece uma conversa nova.",
  conversaSemMensagens: "Digite a primeira mensagem abaixo. 🦜",
  conversaCarregando: "Abrindo a conversa…",
  conversaProcurando: "Procurando nas notas…",
  conversaParar: "Parar",
  conversaEnviar: "Enviar",
  conversaVoce: "Você",
  conversaKaru: "🦜 Karu",
  conversaFechar: "Fechar Chat",
  conversaFecharHistorico: "Fechar conversas",
  conversaBuscar: "Buscar conversas…",
  conversaHistoricoVazio: "Nenhuma conversa encontrada.",
  conversaInterrompida: "Resposta interrompida.",
  conversaSemTitulo: "Conversa nova",
  conversaSessaoExpirada:
    "A sua sessão expirou. O seu rascunho continua guardado; entre de novo para continuar.",
  conversaCusto:
    "O teto de custo do dia foi atingido. Amanhã a conversa volta.",

  /** Propostas dentro da conversa */
  propostaTitulo: "Proposta de mudança",
  propostaArquivo: "Arquivo",
  propostaTag: "📐 Proposta de alteração",
  propostaVerMudancas: "👁️ Ver mudanças",
  propostaOcultarMudancas: "🙈 Ocultar mudanças",
  propostaSemMudanca: "Nenhuma alteração de texto registrada.",
  propostaAprovar: "Aprovar",
  propostaRecusar: "Recusar",
  propostaAprovando: "Aprovando…",
  propostaRecusando: "Recusando…",
  propostaAprovada: "Aprovada. A nota mudou.",
  propostaRecusada: "Recusada. Nada mudou.",
  propostaMudou: "A nota mudou desde a proposta",
  propostaMudouTexto: "Nada foi aplicado. Peça de novo para ver o que mudou.",
  propostaPendentes: "Propostas pendentes",
  propostaHistorico: "📜 Histórico de propostas",
  propostaHistoricoFiltro: "Filtrar histórico por estado",
  propostaHistoricoFiltros: {
    todas: "Todas decididas", aplicada: "Aplicada", recusada: "Recusada",
    desfeita: "Desfeita", desatualizada: "Desatualizada", falhou: "Falhou",
  },
  propostaHistoricoVazio: "Nenhuma proposta neste estado.",
  propostaHistoricoCarregando: "Carregando histórico...",
  propostaHistoricoFalha: "Não foi possível carregar o histórico.",
  propostaEstados: { aplicada: "aplicada ✅", recusada: "recusada 🗑️", desfeita: "desfeita ↩️" } as Readonly<Record<string, string>>,
  propostaEsperando: (total: number) => total === 1 ? "1 proposta esperando você" : `${total} propostas esperando você`,
  propostaVerPropostas: "Ver propostas →",
  propostaPendentesMenu: "Propostas",
  propostaVazio: "Nenhuma proposta pendente.",
  propostaNaoSua: "Só quem pediu pode aprovar esta.",
  inboxOrganizar: "Organizar inbox",
  inboxOrganizando: "Estou organizando a inbox. 🦜",
  inboxOrganizada: "Deixei as propostas para você conferir. 🦜",
  inboxFalha: "Não consegui organizar a inbox agora. Tente de novo.",

  /** Erros da conversa — sempre com um caminho */
  erroConversa: {
    custo: {
      titulo: "O teto de custo do dia foi atingido",
      descricao: "Amanhã a conversa volta.",
    },
    sessao: {
      titulo: "A sua sessão expirou",
      descricao: "O seu rascunho continua guardado; entre de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Não consegui continuar a conversa",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Entrar e primeiro acesso */
  entrarTitulo: "Entrar",
  entrarTexto: "Use o identificador e a senha que você criou no primeiro acesso.",
  campoIdentificador: "Identificador",
  campoSenha: "Senha",
  lembrarAparelho: "Lembrar este aparelho",
  entrarAcao: "Entrar",
  entrando: "Entrando…",
  irParaPrimeiroAcesso: "Primeiro acesso",
  sessaoExpiradaTitulo: "A sua sessão expirou",
  sessaoExpiradaTexto: "Entre de novo que eu guardo o caminho de onde você parou. 🦜",

  primeiroAcessoTitulo: "Primeiro acesso",
  primeiroAcessoTexto: "Use o código do convite para criar a sua senha.",
  campoConvite: "Código do convite",
  campoNovaSenha: "Nova senha",
  campoConfirmarSenha: "Confirme a nova senha",
  senhaAjuda: "De 10 a 256 caracteres.",
  criarSenhaAcao: "Criar senha e entrar",
  voltarAoEntrar: "Já tenho senha",
  salvandoSenha: "Salvando a sua senha…",

  /** Esqueci a senha — só explica, não pede nada e não revela se a pessoa existe */
  esqueciSenhaLink: "Esqueci a senha",
  esqueciSenhaTitulo: "Esqueci a senha",
  esqueciSenhaTexto:
    "Sem problema. Você cria uma senha nova com um convite. Há dois caminhos:",
  esqueciSenhaCofreTitulo: "Com outro usuário do seu Karu",
  esqueciSenhaCofreTexto:
    "Peça a essa pessoa para gerar um convite pelo menu do Portal. Ela confirma com a própria senha e entrega o código a você.",
  esqueciSenhaTerminalTitulo: "Com o administrador do seu Karu",
  esqueciSenhaTerminalTexto: "Peça para gerar um convite no terminal:",
  esqueciSenhaComando: "karu convite <id>",
  esqueciSenhaEntrega: "O código vale uma vez e por alguns dias. Combine a entrega pessoalmente.",
  esqueciSenhaVoltar: "Voltar para entrar",

  /** Gerar convite (menu da pessoa) */
  conviteMenu: "Gerar convite para alguém",
  conviteTitulo: "Gerar convite para alguém",
  conviteTexto: "Escolha a pessoa e confirme com a sua senha. O código aparece uma vez só.",
  conviteCampoPessoa: "Pessoa",
  convitePessoaVazia: "Escolha a pessoa",
  conviteCampoSenha: "A sua senha",
  conviteSenhaVazia: "Informe a sua senha para confirmar.",
  conviteConfirmar: "Gerar convite",
  conviteGerando: "Gerando…",
  conviteFechar: "Fechar",
  conviteCodigoTitulo: "Entregue este código a",
  conviteCopiar: "Copiar",
  conviteCopiado: "Copiado",
  conviteValidade: "Vale até",
  conviteEntrega: "O código aparece uma única vez. Entregue-o pessoalmente.",

  /** Aviso de convite para quem recebeu */
  avisoConviteTitulo: "Alguém gerou um convite para você",
  avisoConviteGerou: "gerou um convite para você em",
  avisoConviteAlerta: "Se não foi você que pediu, fale com quem gerou.",
  avisoConviteOk: "Entendi",

  /** Estados de carregamento */
  carregandoCofre: "Abrindo o seu cofre…",
  carregandoNota: "Buscando a nota…",
  pensando: "Karu está pensando…",

  /** Estado vazio */
  vazioTitulo: "Ainda não há nada por aqui",
  vazioTexto: "Que tal começar pela primeira nota?",
  vazioAcao: "Ir para o início",

  /** Estado "em breve" */
  emBreveSelo: "Em breve",
  emBreveTitulo: "Isso está chegando",
  emBreveTexto: "Quer ser avisado quando ficar pronto?",
  emBreveTarefasTexto: "A tela de Tarefas volta logo depois da porta de escrita.",
  emBreveMapaTexto: "O Mapa de Conexões está sendo preparado com carinho.",

  /** Mapa de Conexões (PK-V2-MAPA) */
  mapaTitulo: "Mapa de Conexões",
  mapaDescricao:
    "Explore as conexões entre as suas notas. Clique em um nó para abrir a nota, arraste para explorar ou use a roda do mouse para aproximar.",
  mapaFiltroRotulo: "Filtrar mapa por ambiente",
  mapaTodos: "Todos",
  mapaCompartilhado: "Compartilhado",
  mapaCarregando: "Construindo conexões do cofre…",
  mapaNota: "nota",
  mapaNotas: "notas",
  mapaConexao: "conexão",
  mapaConexoes: "conexões",
  mapaTruncado: "mostrando as principais",
  mapaSeloExemplo: "Exemplo",
  mapaSeloExemploAviso: "Mostrando dados de exemplo (não é o seu cofre).",
  mapaZoomMais: "Aproximar",
  mapaZoomMenos: "Afastar",
  mapaCentralizar: "Centralizar visualização",
  mapaCanvasRotulo: "Mapa interativo das conexões entre notas",
  mapaVazioTitulo: "Nenhuma nota neste filtro",
  mapaVazioTexto: "Crie ou vincule notas com [[wikilinks]] para ver as conexões aparecerem aqui.",
  erroMapa: {
    titulo: "Não consegui montar o mapa agora",
    descricao: "Tente novamente em alguns instantes.",
    acao: "Tentar de novo",
  },

  /** Tarefas (UX-3) — só leitura por enquanto */
  carregandoTarefas: "Abrindo as tarefas…",
  tarefasTitulo: "A Fazer",
  tarefasModoTitulo: "Tarefas",
  tarefasPendente: "pendente",
  tarefasPendentes: "pendentes",
  tarefasFiltroRotulo: "Filtrar por ambiente",
  tarefasAtividadeRotulo: "Atividade",
  tarefasTodos: "Todos",
  tarefasCompartilhado: "Compartilhado",
  tarefasModos: "Modos de Tarefas",
  tarefasProjetosTitulo: "Projetos",
  tarefasComprasTitulo: "Compras",
  tarefasAreasTitulo: "Áreas",
  tarefasDescricao: "Tarefas organizadas de acordo com seu prazo, independente de serem avulsas ou relacionadas a projetos ou áreas de conhecimento/interesse.",
  tarefasProjetosDescricao: "Bloco de atividades relacionadas a algum objetivo com prazo definido e/ou previsão de encerramento em algum momento.",
  tarefasAreasDescricao: "Bloco de atividades que não tem objetivo que o encerra nem prazo definido; pode perdurar enquanto fizer sentido para os usuários.",
  tarefasComprasDescricao: "Listas de compras e mercado da casa e de cada pessoa.",
  tarefasReferencia: "Referência",
  tarefasFonte: "📁",
  tarefasVerResto: (restantes: number): string =>
    `Ver ${restantes === 1 ? "a outra tarefa" : `as outras ${restantes} tarefas`} no projeto`,
  tarefasBlocoAtivoVazio: "Nada em aberto por aqui. Quer pensar no próximo passo?",
  tarefasProjetoVazio: "Nenhuma próxima ação disponível neste painel.",
  tarefasEmBreve: "Em breve",
  tarefasAbrirNota: "Abrir nota",
  tarefasAmbiente: "Ambiente",
  tarefasPrazo: "Prazo",
  tarefasHorario: "às",
  tarefasGrupoAtrasadas: "Atrasadas",
  tarefasGrupoHoje: "Para Hoje",
  tarefasGrupoAvulsas: "Rapidinhas",
  tarefasGrupoCompras: "Compras",
  tarefasGrupoCronograma: "Próximos 14 Dias",
  tarefasGrupoProjetos: "Projetos",
  tarefasGrupoAreas: "Áreas",
  tarefasGrupoVazio: "Nada por aqui.",
  tarefasProjetosVencidos: "Projetos com prazo vencido",
  tarefasVazioTitulo: "Nada pendente por aqui",
  tarefasVazioTexto: "Quando algo aparecer, eu mostro neste painel. 🦜",

  /** Escrita: marcar, editar, criar e desfazer */
  marcarDesfazer: "Desfazer",
  marcarFeito: "Tarefa marcada.",
  marcarReaberta: "Tarefa reaberta.",
  marcarDesfeito: "Desfeito.",
  marcarErro: "Não consegui marcar a tarefa agora.",
  tarefaSalvando: "Salvando…",
  tarefaConcluidaNota: "✅ Tarefa concluída no cofre!",
  tarefaReabertaNota: "↩️ Tarefa reaberta no cofre!",
  tarefaErroNota: "Erro ao atualizar tarefa.",
  tarefaErroConexao: "Erro de conexão ao salvar status da tarefa.",

  editarAcao: "Editar",
  editarTitulo: "Editar a nota",
  editarAjuda: "Edite o texto à vontade. «Nas minhas palavras» é seu.",
  editarSalvar: "Salvar",
  editarSalvando: "Salvando…",
  editarCancelar: "Voltar à Leitura",
  editarSelo: "✏️ Edição Soberana",
  editarSalvarDica: "Salvar alterações (Ctrl+S ou ⌘+S)",
  editarPronto: "Pronto",
  editarAlterado: "Alterações não salvas",
  editarSalvo: "Salvo com sucesso!",
  editarFalhou: "Falha ao salvar",
  editarConflito: "A nota mudou",
  conflitoTitulo: "A nota mudou enquanto você editava",
  conflitoTexto:
    "Para não perder nada, veja a versão nova ou copie o seu texto e cole depois.",
  conflitoVerNova: "Ver a versão nova",
  conflitoCopiar: "Copiar o meu texto",
  conflitoCopiado: "Copiado",
  conflitoCopiarManual: "Não consegui copiar. Seu texto está selecionado para você copiar.",
  editarErroTitulo: "Não consegui salvar agora",

  novaNotaAcao: "Criar",
  novaNotaTitulo: "Nova nota",
  novaNotaOnde: "Onde",
  novaNotaTipo: "Tipo",
  novaNotaTituloCampo: "Título",
  novaNotaCriar: "Criar",
  novaNotaCriando: "Criando…",
  novaNotaCancelar: "Cancelar",
  novaNotaFonte: "Link ou origem da fonte",
  novaNotaData: "Data do registro",
  novaNotaSemData: "Escolha a data do registro.",
  novaNotaRegistroRepetido: {
    titulo: "Já existe um registro nessa data",
    descricao: "Abra o diário desse dia para continuar.",
  },
  novaNotaSemTitulo: "Dê um título à nota.",
  tipoNota: "Nota",
  tipoProjeto: "Projeto",
  tipoArea: "Área",
  tipoFonte: "Fonte",
  tipoRegistro: "Registro",

  historicoMenu: "Últimas alterações",
  historicoTitulo: "Últimas alterações",
  historicoVazio: "Nada mudou por aqui ainda.",
  historicoDesfazer: "Desfazer",
  historicoDesfazendo: "Desfazendo…",
  historicoDesfeito: "Desfeito.",
  historicoJaDesfeito: "Já desfeito",
  historicoTipoEditar: "Editou",
  historicoTipoCriar: "Criou",
  historicoTipoMarcar: "Marcou",
  historicoTipoDesfazer: "Desfez",
  historicoTipoOutro: "Mudou",
  historicoFechar: "Fechar",

  /** Página não encontrada */
  naoEncontradaTitulo: "Não achei essa página",
  naoEncontradaTexto: "Vamos voltar ao início?",
  voltarAoInicio: "Voltar ao início",

  /** Originais guardados no computador de quem navega */
  originaisTitulo: "Arquivo no seu computador",
  originaisProcurando: "Procurando no seu computador…",
  originaisCaminhoInvalido: "Esse caminho não é válido.",
  originaisForaDoComputador:
    "Este arquivo está no seu computador, não no servidor. Abra o Portal pelo notebook onde ele está guardado.",
  originaisServidorDesligado:
    "O servidor de originais está desligado neste computador. Ligue-o e recarregue esta página.",
  originaisDicaServidor:
    "No notebook, confira se o servidor de originais está ligado (karu armazenamento).",

  /** Tela de início */
  inicioTitulo: "Por onde você quer começar hoje?",
  inicioTexto:
    "Escolha uma nota no menu ao lado. Tudo fica em ordem, para você pensar melhor.",

  /** Leitura de nota */
  notaChatIcone: "💬",
  notaChatModalIcone: "🦜",
  notaChatFecharIcone: "✕",
  notaChatAcao: "Conversar com Karu AI sobre esta nota (/compact)",
  notaChatTitulo: "Discutir nota com Karu AI",
  notaChatFechar: "Fechar",
  notaChatModo: "Modo de Injeção:",
  notaChatCompact: "🎯 Síntese Generosa (/compact)",
  notaChatCompactDescricao: "Preserva a tese central, opinião do autor, pontos-chave substanciais e conclusões. Economiza até 90% de tokens.",
  notaChatIntegral: "📄 Texto Integral",
  notaChatIntegralDescricao: "Insere todo o Markdown original. Ideal para notas curtas ou análise minuciosa linha a linha.",
  notaChatDestino: "Destino no Chat:",
  notaChatAtual: "💬 Na Conversa Atual",
  notaChatConversaEmAndamento: "Conversa em Andamento",
  notaChatAtualDescricao: (titulo: string) => `"${titulo.substring(0, 45)}" — mantém o histórico aberto e insere o card desta nota.`,
  notaChatNova: "➕ Criar Nova Conversa",
  notaChatNovaDescricao: (titulo: string) => `Abre uma sessão focada: "Sobre: ${titulo.substring(0, 35)}".`,
  notaChatCancelar: "Cancelar",
  notaChatConfirmar: "🚀 Injetar e Abrir Chat",
  notaChatDestilando: "⏳ Destilando síntese generosa...",
  notaChatPlaceholder: (titulo: string) => `Pergunte algo ao Karu sobre [[${titulo}]]...`,
  notaChatSucessoCompact: "✅ Síntese generosa (/compact) incorporada ao chat!",
  notaChatSucessoIntegral: "✅ Nota completa anexada ao contexto da conversa!",
  notaChatErro: (erro: string) => "Erro ao injetar contexto da nota: " + erro,
  conversaCompactada: (mensagens: number) => `🗜️ A parte antiga da conversa foi resumida (${mensagens} mensagens). Nada foi apagado.`,
  conversaCompactadaDica: "O resumo traz só as gravações com recibo.",
  notaSelo: "Nota do cofre",
  notaRodape: "Karu • Segundo Cérebro Familiar • Memória colaborativa do nosso lar",
  notaInformacoes: "Informações da nota",
  notaAcoes: "Ações da nota",
  markdownTabela: "Tabela",
  notaAmbiente: "Ambiente",
  notaAutor: "Autor",
  notaSemValor: "—",

  /** Erros — sempre com uma rota, nunca derrotista */
  erro: {
    notaNaoEncontrada: {
      titulo: "Não achei essa nota",
      descricao: "Talvez ela tenha mudado de lugar.",
    },
    cofreNaoEncontrado: {
      titulo: "Não achei o seu cofre",
      descricao: "O índice de notas não apareceu.",
    },
    caminhoInvalido: {
      titulo: "Esse caminho não funcionou",
      descricao: "Vamos procurar alternativa.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    respostaInesperada: {
      titulo: "Algo veio diferente do que eu esperava",
      descricao: "Vamos tentar outra vez.",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    abrirNota: {
      titulo: "Não consegui abrir essa nota",
      descricao: "Tente de novo em instantes.",
    },
    carregarCofre: {
      titulo: "Não consegui carregar o cofre",
      descricao: "Confira se ele está ligado e tente de novo.",
    },
  },

  /** Entrar — mensagens genéricas, que nunca revelam se a pessoa existe */
  erroEntrar: {
    credenciais: {
      titulo: "Identificador ou senha não conferem",
      descricao: "Vamos tentar de novo?",
    },
    limite: {
      titulo: "Muitas tentativas",
      descricao: "Espere um pouco antes de tentar de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Algo não saiu como esperado",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Primeiro acesso — o convite vale uma vez e vence em dias */
  erroPrimeiroAcesso: {
    convite: {
      titulo: "Convite inválido ou expirado",
      descricao: "Pegue um código novo no terminal e tente outra vez.",
    },
    senhaCurta: {
      titulo: "A senha ficou curta",
      descricao: "Use pelo menos 10 caracteres.",
    },
    senhasDiferentes: {
      titulo: "As senhas não são iguais",
      descricao: "Confirme a nova senha com calma.",
    },
    limite: {
      titulo: "Muitas tentativas",
      descricao: "Espere um pouco antes de tentar de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Algo não saiu como esperado",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Convite gerado por outra pessoa — genérico no que não existe */
  erroConvite: {
    senhaIncorreta: {
      titulo: "Senha incorreta",
      descricao: "Confira a sua senha e tente de novo.",
    },
    propria: {
      titulo: "Essa é a sua própria conta",
      descricao: "Para a sua senha, peça ajuda a outro usuário do seu Karu.",
    },
    semSenha: {
      titulo: "Essa pessoa ainda não entrou",
      descricao: "O primeiro convite é gerado pelo administrador do seu Karu.",
    },
    naoEncontrada: {
      titulo: "Não achei essa pessoa",
      descricao: "Confira o identificador e tente outra vez.",
    },
    limite: {
      titulo: "Muitas tentativas",
      descricao: "Espere um pouco antes de tentar de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Algo não saiu como esperado",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Busca — sempre com um caminho */
  erroBusca: {
    consultaVazia: {
      titulo: "Digite alguma coisa",
      descricao: "Escreva uma palavra para eu procurar.",
    },
    consultaLonga: {
      titulo: "A consulta ficou longa demais",
      descricao: "Use até 200 caracteres.",
    },
    ambiente: {
      titulo: "Não achei esse ambiente",
      descricao: "Escolha outro na lista.",
    },
    limite: {
      titulo: "Muitos resultados pedidos",
      descricao: "Tente de novo com menos.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Não consegui procurar agora",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Telegram — sem revelar nada além do vínculo */
  erroTelegram: {
    limite: {
      titulo: "Muitas tentativas",
      descricao: "Espere um pouco antes de tentar de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Algo não saiu como esperado",
      descricao: "Vamos tentar outra vez.",
    },
  },

  /** Sair — nunca esconde que a sessão continuou aberta no servidor */
  erroSair: {
    titulo: "Não consegui encerrar a sessão",
    // O título já diz o que houve; aqui fica só a causa provável e o caminho (sem repetir o título).
    descricao: "A conexão caiu?",
    acao: "Tentar sair de novo",
  },

  /** Tarefas — o painel não abriu */
  erroTarefas: {
    titulo: "Não consegui abrir as tarefas",
    descricao: "Vamos tentar de novo?",
    acao: "Tentar de novo",
  },

  /** Escrita — sempre com um caminho, sem revelar detalhe técnico */
  erroEscrita: {
    limite: {
      titulo: "Muitas tentativas",
      descricao: "Espere um pouco antes de tentar de novo.",
    },
    demorou: {
      titulo: "Isso demorou mais que o normal",
      descricao: "Quer tentar de novo?",
    },
    semResposta: {
      titulo: "Não consegui falar com o seu cofre agora",
      descricao: "Ele está ligado?",
    },
    generica: {
      titulo: "Não consegui salvar agora",
      descricao: "Vamos tentar outra vez.",
    },
    repetida: {
      titulo: "Já existe uma nota com esse nome",
      descricao: "Escolha outro título.",
    },
    grande: {
      titulo: "Essa nota ficou grande demais",
      descricao: "O limite é 1 MB.",
    },
    mudou: {
      titulo: "A nota mudou depois disso",
      descricao: "Não deu para desfazer sem mexer no que veio depois.",
    },
  },

  /** Painel de apoio (UX-5) */
  apoioAbrir: "Ajuda e atalhos",
  apoioRotulo: "Painel de apoio",
  apoioBarraRotulo: "Ferramentas de apoio",
  apoioFechar: "Fechar painel de apoio",
  apoioAbaAtalhos: "Atalhos",
  apoioAbaAtalhosTitulo: "Atalhos de teclado",
  apoioAbaAjuda: "Ajuda",
  apoioAbaAjudaTitulo: "Ajuda rápida",
  apoioAbaRecentes: "Recentes",
  apoioAbaRecentesTitulo: "Últimos documentos abertos",
  apoioAbaTarefaRapida: "Tarefa rápida",
  apoioAbaTarefaRapidaTitulo: "Tarefa rápida",
  apoioTarefaRapidaEmBreve: "Em breve: anotar uma tarefa rápida sem sair da nota.",
  apoioTarefaRapidaPlaceholder: "Ex.: Comprar aveia, Revisar contrato amanhã, Ligar sexta…",
  apoioTarefaRapidaDestino: "Ambiente da tarefa",
  apoioTarefaRapidaAuto: "Auto",
  apoioTarefaRapidaEnviar: "Adicionar",
  apoioTarefaRapidaSalvando: "Salvando…",
  apoioTarefaRapidaSalva: "Tarefa anotada.",
  apoioTarefaRapidaSalvaEm: (caminho: string) => `Tarefa salva em ${caminho}!`,
  apoioTarefaRapidaSalvas: (itens: readonly { readonly texto: string; readonly caminho: string }[]) =>
    `${itens.length} tarefas salvas: ${itens.map((it) => `${it.texto} (${it.caminho})`).join("; ")}.`,
  apoioTarefaRapidaDataAmbigua: "Indique uma só data para a tarefa.",
  apoioTarefaRapidaErroDetalhe: (detalhe: string) => `Erro ao adicionar: ${detalhe}`,
  apoioTarefaRapidaErro: "Não consegui anotar a tarefa agora. Tente de novo.",
  apoioRecentesVazio: "Nenhuma nota aberta nesta sessão ainda.",
  apoioAtalhos: [
    { teclas: "/ ou Ctrl+K", descricao: "Pesquisar dentro das notas do cofre" },
    { teclas: "↓ / ↑", descricao: "Percorrer resultados da busca ou notas filtradas na lateral" },
    { teclas: "Ctrl+S", descricao: "Salvar a nota em edição" },
    { teclas: "Tab", descricao: "Inserir recuo ao editar uma nota" },
    { teclas: "Enter", descricao: "Enviar mensagem para Karu (Shift+Enter quebra linha)" },
    { teclas: "← / → / Home / End", descricao: "Trocar de aba na tela A Fazer" },
    { teclas: "← / →", descricao: "Ajustar a largura da barra lateral (no divisor)" },
    { teclas: "Esc", descricao: "Fechar busca, diálogos, filtro da lateral e este painel" },
  ],
  apoioAjudaSecoes: [
    {
      titulo: "A Fazer",
      texto: "Reúne tarefas de hoje, atrasadas, rapidinhas, compras, projetos e áreas, com filtro por ambiente.",
    },
    {
      titulo: "Mapa de Conexões",
      texto: "Mostra como suas notas se ligam por [[wikilinks]]. Arraste para explorar e clique em um nó para abrir a nota.",
    },
    {
      titulo: "Busca e árvore",
      texto: "Use a lupa no topo (/ ou Ctrl+K) para procurar dentro das notas, a caixa à esquerda para filtrar por nome e + Criar para abrir uma nota nova.",
    },
    {
      titulo: "Conversa e botão ?",
      texto: "Escreva na barra lá embaixo para conversar com Karu e clique em ? para abrir este painel sem sair da nota. 🦜",
    },
    {
      titulo: "Menu da pessoa e Telegram",
      texto: "No canto superior direito você vincula o Telegram, gera convites, vê alterações recentes e troca o tema claro/escuro.",
    },
  ],
  apoioAjudaItens: [
    "Use a árvore à esquerda ou aperte / (ou Ctrl+K) para encontrar qualquer nota.",
    "Dentro de uma nota, clique em Editar para alterar o texto e salve com Ctrl+S.",
    "Em A Fazer, acompanhe suas tarefas, compras, projetos e áreas.",
    "Use a barra lá embaixo para conversar com Karu sem perder o fio. 🦜",
  ],
} as const;
