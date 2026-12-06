import type { RespostaGrafoApi } from "../nucleo/grafo";

/**
 * Grafo de exemplo sintético alinhado a `fixtures/cofre-exemplo`, usado enquanto
 * a rota real `GET /api/v1/grafo` não estiver disponível no servidor e nos testes.
 */
export const GRAFO_EXEMPLO: RespostaGrafoApi = {
  nos: [
    {
      caminho: "compartilhado/Lista de compras.md",
      titulo: "Lista de compras",
      ambiente: "compartilhado",
      tipo: "tarefas_avulsas",
    },
    {
      caminho: "compartilhado/projetos/Viagem de julho.md",
      titulo: "Viagem de julho",
      ambiente: "compartilhado",
      tipo: "projeto",
    },
    {
      caminho: "compartilhado/areas/Orçamento da casa.md",
      titulo: "Orçamento da casa",
      ambiente: "compartilhado",
      tipo: "area",
    },
    {
      caminho: "compartilhado/notas/Combinados da casa.md",
      titulo: "Combinados da casa",
      ambiente: "compartilhado",
      tipo: "nota",
    },
    {
      caminho: "usuario1/projetos/Padaria de sábado.md",
      titulo: "Padaria de sábado",
      ambiente: "usuario1",
      tipo: "projeto",
    },
    {
      caminho: "usuario1/areas/Cozinha.md",
      titulo: "Cozinha",
      ambiente: "usuario1",
      tipo: "area",
    },
    {
      caminho: "usuario1/notas/Fermentação natural.md",
      titulo: "Fermentação natural",
      ambiente: "usuario1",
      tipo: "nota",
    },
    {
      caminho: "usuario1/notas/Farinhas.md",
      titulo: "Farinhas",
      ambiente: "usuario1",
      tipo: "nota",
    },
    {
      caminho: "usuario1/notas/Leituras do mês.md",
      titulo: "Leituras do mês",
      ambiente: "usuario1",
      tipo: "nota",
    },
    {
      caminho: "usuario2/projetos/Corrida de 10 km.md",
      titulo: "Corrida de 10 km",
      ambiente: "usuario2",
      tipo: "projeto",
    },
    {
      caminho: "usuario2/areas/Saúde.md",
      titulo: "Saúde",
      ambiente: "usuario2",
      tipo: "area",
    },
    {
      caminho: "usuario2/notas/Hábitos pequenos.md",
      titulo: "Hábitos pequenos",
      ambiente: "usuario2",
      tipo: "nota",
    },
    {
      caminho: "usuario2/notas/Planilha de gastos.md",
      titulo: "Planilha de gastos",
      ambiente: "usuario2",
      tipo: "nota",
    },
  ],
  arestas: [
    {
      origem: "usuario1/projetos/Padaria de sábado.md",
      destino: "usuario1/notas/Fermentação natural.md",
    },
    {
      origem: "usuario1/projetos/Padaria de sábado.md",
      destino: "usuario1/areas/Cozinha.md",
    },
    {
      origem: "usuario1/notas/Fermentação natural.md",
      destino: "usuario1/notas/Farinhas.md",
    },
    {
      origem: "usuario1/areas/Cozinha.md",
      destino: "compartilhado/Lista de compras.md",
    },
    {
      origem: "compartilhado/notas/Combinados da casa.md",
      destino: "compartilhado/Lista de compras.md",
    },
    {
      origem: "compartilhado/notas/Combinados da casa.md",
      destino: "usuario1/areas/Cozinha.md",
    },
    {
      origem: "compartilhado/projetos/Viagem de julho.md",
      destino: "compartilhado/areas/Orçamento da casa.md",
    },
    {
      origem: "compartilhado/areas/Orçamento da casa.md",
      destino: "usuario2/notas/Planilha de gastos.md",
    },
    {
      origem: "usuario2/projetos/Corrida de 10 km.md",
      destino: "usuario2/areas/Saúde.md",
    },
    {
      origem: "usuario2/projetos/Corrida de 10 km.md",
      destino: "usuario2/notas/Hábitos pequenos.md",
    },
    {
      origem: "usuario2/notas/Hábitos pequenos.md",
      destino: "usuario1/notas/Leituras do mês.md",
    },
  ],
  total_nos: 13,
  truncado: false,
};
