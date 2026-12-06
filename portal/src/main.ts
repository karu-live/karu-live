import "./estilo/fontes.css";
import "./estilo/tokens.css";
import "./estilo/base.css";
import "./estilo/tokens-paridade-v1.css";
import "./estilo/moldura.css";
import "./estilo/leitura-nota.css";
import "./estilo/leitor-nota.css";
import "./estilo/nota-chat.css";
import "./estilo/tarefas.css";
import "./estilo/editor-nota.css";
import "./estilo/autocomplete-wikilink.css";
import "./estilo/conversa.css";
import "./estilo/inbox.css";
import "./estilo/painel-apoio.css";
import "./estilo/mapa.css";
import "./estilo/notificacoes.css";
import "./estilo/vinculos.css";
import { iniciarPortal } from "./aplicacao";

const app = document.getElementById("app");
if (app) {
  iniciarPortal(app);
}
