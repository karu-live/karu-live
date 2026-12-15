"""O que o bot diz, na voz do Karu: informal com elegância, curto, sem gírias.

Textos em texto puro (sem marcação); os que levam formatação são montados em `formato`.
Nenhum deles revela nada do cofre.
"""

from __future__ import annotations

NAO_VINCULADO = (
    "Oi! Ainda não sei quem você é por aqui. 🦜\n"
    "No Portal do Karu, clique no seu nome (no topo da tela), escolha Telegram e gere um código. "
    "Depois mande aqui: /vincular CÓDIGO"
)
VINCULO_FEITO = (
    "Pronto, {nome}: esta conversa agora é sua no Karu. Mande /ajuda para ver o que eu faço."
)
CODIGO_RECUSADO = (
    "Esse código não vale: pode estar errado, vencido ou já usado. "
    "Gere um novo no Portal e tente de novo."
)
SEM_CODIGO = "Faltou o código. Gere um no Portal e mande: /vincular CÓDIGO"
LIMITE = "Calma: foram tentativas demais. Tente de novo em {segundos} s."
VINCULO_DESFEITO = "Desvinculei esta conversa. Para voltar, gere um código novo no Portal."
SEM_VINCULO_PARA_DESFAZER = "Esta conversa não estava vinculada a ninguém."
SO_PRIVADO = "Por segurança, só vinculo em conversa privada comigo."
AJUDA = (
    "Eu entendo:\n"
    "texto solto: guardo na sua caixa de entrada (com botão para desfazer)\n"
    "áudio, foto, documento ou mensagem recebida: transcrevo ou guardo com ficha em fontes/\n"
    "/tarefa TEXTO: anoto nas suas tarefas (aceito amanhã, sexta, 📅 2026-12-31)\n"
    "/compra ITEM: anoto na lista de compras\n"
    "# TEXTO: tarefa rápida; $ ITEM: compra rápida\n"
    "@CAMINHO TEXTO: proponho anotação no arquivo; %: modo avançado (em breve)\n"
    "/conversas: suas conversas; /conversas buscar TEXTO; /conversas continuar N; /conversas sair\n"
    "/hoje mostra as tarefas de hoje. Use /hoje 7 para ver 7 dias a partir de hoje. "
    "Também vale /tarefas, /afazeres e /todo.\n"
    "/feito N conclui a tarefa de número N da última lista. "
    "Também vale /concluir, /check, /ok e /done.\n"
    "/apagar descarta a última captura da sua caixa de entrada. "
    "Também vale /descartar e /desfazer.\n"
    "Depois de concluir ou descartar, você pode tocar em Desfazer.\n"
    "/buscar TERMO: lista notas. Mande o número de um resultado para ler.\n"
    "/open TERMO: abre uma nota pelo termo, caminho ou número.\n"
    "/status: mostra como está o cofre. /portal: abre o Portal.\n"
    "/pergunta TEXTO ou ? TEXTO no começo da mensagem: faço uma consulta à IA.\n"
    "/email: recolhe os e-mails com a etiqueta ak3 no Gmail.\n"
    "/desvincular: solto esta conversa da sua pessoa\n"
    "/ajuda: esta lista"
)
GUARDEI = "Guardei na sua caixa de entrada: {titulo}. 🦜"
GUARDEI_ANALISANDO = (
    "Guardei na sua caixa de entrada: {titulo}. 🦜\n"
    "Estou lendo com calma em segundo plano e aviso quando terminar."
)
ENRIQUECIDA = (
    "Terminei de ler {titulo}: complemento pronto ({detalhes}). Dá uma olhada no Portal. 🦜"
)
ENRIQUECIMENTO_SEM_ORCAMENTO = (
    "{titulo} ficou guardada, mas sem o complemento: o limite de gasto com IA de hoje foi usado."
)
TAREFA_ANOTADA = "Anotei nas suas tarefas: {linha}"
TAREFAS_ANOTADAS = "Anotei {total} tarefas:\n{lista}"
COMPRA_ANOTADA = "Anotei na lista de compras: {item}"
ROTULO_DESFAZER = "Desfazer"
SEM_TEXTO_TAREFA = "Faltou a tarefa. Por exemplo: /tarefa ligar para a oficina amanhã"
SEM_TEXTO_COMPRA = "Faltou o item. Por exemplo: /compra café"
SEM_LISTA_DE_COMPRAS = "Este cofre ainda não tem uma lista de compras. Crie uma no Portal."
TEXTO_COM_SEGREDO = (
    "Não anoto isso: parece conter senha, segredo ou uma instrução. "
    "Se for outra coisa, reescreva sem essas palavras."
)
DATA_AMBIGUA = (
    "Vi mais de uma data nessa tarefa e não quero adivinhar qual vale, então não anotei nada. "
    "Mande de novo com uma só, por exemplo: /tarefa pagar o boleto 📅 2026-12-01 🦜"
)
TEXTO_LONGO = "Esse texto é grande demais para uma tarefa (até 200 caracteres)."
DESFEITO = "Desfeito. 🦜"
DESFAZER_MUDOU = (
    "O arquivo mudou desde a operação. Confira o que mudou no Portal antes de desfazer."
)
DESFAZER_JA_FEITO = "Isso já foi desfeito, ou não é mais possível desfazer."
DESFAZER_NEGADO = "Só quem fez a operação pode desfazer por aqui."
DESFAZER_FALHOU = "Não consegui desfazer agora. Tente pelo Portal."
COMANDO_DESCONHECIDO = "Esse comando eu ainda não conheço. Mande /ajuda para ver os que conheço."
HOJE_VAZIO = "Nenhuma tarefa para hoje."
HOJE_PERIODO = "Tarefas para {dias} dias a partir de hoje"
HOJE_PERIODO_VAZIO = "Nenhuma tarefa nesse período."
HOJE_DICA = "Para ver mais dias, mande /hoje 7."
HOJE_USO = "Use /hoje ou informe um número de dias, como /hoje 7."
FEITO_USO = "Mande /feito com o número da tarefa, como /feito 1. Veja os números em /hoje."
FEITO_SEM_TAREFA = "Não achei esse número na última lista. Mande /hoje para atualizar."
FEITO_LISTA_MUDOU = "A lista mudou. Mande /hoje para conferir os números de novo."
FEITO_CONCLUIDO = "Concluí a tarefa «{tarefa}»."
APAGAR_USO = "Mande só /apagar para descartar a última captura da sua caixa de entrada."
APAGAR_VAZIO = "Sua caixa de entrada está sem capturas para descartar."
APAGAR_CONFLITO = "A captura mudou ou tem uma proposta pendente. Confira no Portal."
APAGAR_FEITO = "Descartei a captura «{titulo}» da sua caixa de entrada."
BUSCA_SEM_TERMO = "Faltou o que procurar. Por exemplo: /buscar fermentação"
BUSCA_VAZIA = "Não achei nada com isso. Tente outra palavra."
BUSCA_LONGA = "A busca aceita até 200 caracteres."
FALHA = "Não consegui fazer isso agora. Tente de novo daqui a pouco."
NAO_GUARDEI = "Não consegui gravar agora; nada foi alterado. Tente de novo daqui a pouco."
MODO_AVANCADO_INDISPONIVEL = "O modo avançado ainda não está habilitado por aqui. 🦜"
CONVERSAS_INDISPONIVEIS = "Não consigo continuar conversas por aqui agora. Tente no Portal."
CONVERSAS_VAZIAS = "Não achei conversas suas com esse texto."
CONVERSAS_CABECALHO = "Suas conversas:"
CONVERSAS_USO = "Use /conversas buscar TEXTO ou /conversas continuar N. Para sair: /conversas sair."
CONVERSA_SEM_TITULO = "Conversa sem título"
CONVERSA_INVALIDA = "Essa conversa não está na lista. Peça /conversas de novo."
CONVERSA_CONTINUAR = (
    "Vamos continuar esta conversa. Comece sua pergunta com ? ou /pergunta. "
    "Para sair, use /conversas sair."
)
CONVERSA_ENCERRADA = "Saí desta conversa. Sua próxima pergunta começa uma nova."
ANOTACAO_INVALIDA = "Não achei esse arquivo ou faltou texto. Use @caminho/arquivo.md sua anotação."
ANOTACAO_PROPOSTA = "Preparei a anotação em {caminho}. Aprove a proposta no Portal. 🦜"

OPEN_USO = "Mande /open com o título, caminho ou número da nota. Por exemplo: /open fermentação"
OPEN_NUMERO_INVALIDO = "Esse número não está na sua última busca. Mande /buscar com um termo."
OPEN_NAO_ENCONTRADA = "Não consegui abrir essa nota. Mande /buscar para atualizar a lista."
OPEN_PREVIA = "Esta é só uma parte da nota. Leia a versão completa no Portal."
STATUS_USO = "Mande só /status para ver como está o cofre."
STATUS_CABECALHO = "🦜 Estou por aqui e consegui ler o cofre."
STATUS_DISCO = "{livre} GiB livres no disco do cofre."
STATUS_IA = "A IA está configurada."
STATUS_SEM_IA = "A IA ainda precisa ser configurada."
STATUS_COFRE_INDISPONIVEL = "Estou por aqui, mas não consegui consultar o cofre agora."
PORTAL_USO = "Mande só /portal para receber o link."
PORTAL_INDISPONIVEL = "O link do Portal ainda precisa ser configurado nesta instalação."
PERGUNTA_USO = "Escreva sua pergunta depois de /pergunta ou de ? no início da mensagem. 🦜"
PERGUNTA_LONGA = "Encurte a pergunta para até {limite} caracteres e mande de novo."
PERGUNTA_INDISPONIVEL = "Não consegui responder com IA agora. Tente de novo daqui a pouco."
EMAIL_USO = "Mande só /email para recolher o que estiver com a etiqueta ak3."
EMAIL_INDISPONIVEL = "A coleta do Gmail ainda precisa ser configurada nesta instalação."
EMAIL_RESULTADO = "E-mails novos guardados na caixa de entrada: {total}. 🦜"
EMAIL_VAZIO = "Nenhum e-mail novo com a etiqueta ak3. Marque um no Gmail e mande /email de novo."
EMAIL_FALHOU = "Não consegui terminar a coleta do Gmail. Confira a conexão e tente /email de novo."
AUDIO_SEM_CONFIG = "A transcrição de áudio ainda precisa ser configurada nesta instalação."
AUDIO_RUIDO = "Ignorei esse áudio porque pareceu só ruído ou silêncio; nada foi gravado."
AUDIO_FORMATO = (
    "Só consigo transcrever a mensagem de voz do Telegram (pelo microfone). "
    "Esse áudio está em outro formato e nada foi gravado."
)
AUDIO_FALHOU = "Não consegui transcrever esse áudio agora. Tente gravar de novo."
MIDIA_GRANDE = "Esse arquivo passa do limite de tamanho permitido e não foi baixado."
MIDIA_TIPO_PROIBIDO = "Não aceito esse tipo de arquivo por segurança."
MIDIA_NOME_INVALIDO = "O nome desse arquivo não parece seguro e ele foi recusado."
MIDIA_VAZIA = "Esse arquivo veio vazio; nada foi gravado."
MIDIA_DOWNLOAD_FALHOU = "Não consegui baixar esse arquivo do Telegram agora. Tente de novo."
FONTE_GUARDADA = "Guardei o arquivo e criei a ficha em {caminho}. 🦜"
RECEBIDA_GUARDADA = "Guardei a mensagem recebida na sua caixa de entrada: {titulo}. 🦜"
RECEBIDA_GUARDADA_ANALISANDO = (
    "Guardei a mensagem recebida na sua caixa de entrada: {titulo}. 🦜\n"
    "Estou lendo com calma em segundo plano e aviso quando terminar."
)
