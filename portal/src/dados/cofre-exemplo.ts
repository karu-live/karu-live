import type { RespostaArvoreCofre, RespostaNotaCofre } from "../nucleo/api";

export interface DadosCofreFalso {
  readonly arvore: RespostaArvoreCofre;
  readonly notas: Readonly<Record<string, RespostaNotaCofre>>;
}

/**
 * Cópia estática dos principais exemplos de `fixtures/cofre-exemplo` usada apenas nos testes.
 */
export const COFRE_EXEMPLO: DadosCofreFalso = {
  arvore: {
    ambientes: [
      {
        nome: "compartilhado",
        estado: "compartilhado",
        pessoa: null,
        notas: [{ caminho: "compartilhado/Lista de compras.md", titulo: "Lista de compras" }],
        pastas: [
          {
            nome: "projetos",
            caminho: "compartilhado/projetos",
            pastas: [],
            notas: [
              { caminho: "compartilhado/projetos/Viagem de julho.md", titulo: "Viagem de julho" },
            ],
          },
        ],
      },
      {
        nome: "usuario1",
        estado: "pessoa",
        pessoa: { id: "usuario1", ambiente: "usuario1", nome: "Usuário 1" },
        notas: [],
        pastas: [
          {
            nome: "notas",
            caminho: "usuario1/notas",
            pastas: [],
            notas: [
              { caminho: "usuario1/notas/Farinhas.md", titulo: "Farinhas" },
              {
                caminho: "usuario1/notas/Fermentação natural.md",
                titulo: "Fermentação natural",
              },
            ],
          },
          {
            nome: "projetos",
            caminho: "usuario1/projetos",
            pastas: [],
            notas: [
              { caminho: "usuario1/projetos/Padaria de sábado.md", titulo: "Padaria de sábado" },
            ],
          },
        ],
      },
      {
        nome: "usuario2",
        estado: "pessoa",
        pessoa: { id: "usuario2", ambiente: "usuario2", nome: "Usuário 2" },
        notas: [],
        pastas: [
          {
            nome: "notas",
            caminho: "usuario2/notas",
            pastas: [],
            notas: [{ caminho: "usuario2/notas/Hábitos pequenos.md", titulo: "Hábitos pequenos" }],
          },
        ],
      },
      {
        nome: "usuario3",
        estado: "pessoa",
        pessoa: { id: "usuario3", ambiente: "usuario3", nome: "Usuário 3" },
        notas: [],
        pastas: [
          {
            nome: "notas",
            caminho: "usuario3/notas",
            pastas: [],
            notas: [
              { caminho: "usuario3/notas/Plantas de sombra.md", titulo: "Plantas de sombra" },
            ],
          },
        ],
      },
    ],
  },
  notas: {
    "compartilhado/Lista de compras.md": {
      caminho: "compartilhado/Lista de compras.md",
      frontmatter: {
        tipo: "tarefas_avulsas",
        ambiente: "compartilhado",
        autor: "compartilhado",
        criado: "2026-11-01T10:00",
        origem: "obsidian",
      },
      corpo: `# Lista de compras

## Nas minhas palavras

Itens da semana, anotados por quem passa pelo mercado.

## Complemento da IA

Dica: agrupar por seção do mercado reduz o tempo de compra.

## Compras

- [ ] Café
- [ ] Leite
- [ ] Farinha integral
- [x] Ovos
- [ ] Sabão em pó`,
    },
    "compartilhado/projetos/Viagem de julho.md": {
      caminho: "compartilhado/projetos/Viagem de julho.md",
      frontmatter: {
        tipo: "projeto",
        ambiente: "compartilhado",
        autor: "compartilhado",
        criado: "2026-04-20T20:00",
        origem: "obsidian",
      },
      corpo: `# Viagem de julho

## Nas minhas palavras

Passar uma semana na serra em julho, sem pressa.

## Complemento da IA

Itens a decidir: hospedagem, datas e orçamento.

## Próximas ações

- [ ] Comparar três hospedagens
- [ ] Combinar as datas com a família
- [x] Definir o orçamento`,
    },
    "usuario1/notas/Farinhas.md": {
      caminho: "usuario1/notas/Farinhas.md",
      frontmatter: {
        tipo: "nota",
        ambiente: "usuario1",
        autor: "ia",
        criado: "2026-03-05T20:00",
        origem: "obsidian",
      },
      corpo: `# Farinhas

## Nas minhas palavras

*(vazio)*

## Complemento da IA

Resumo das farinhas citadas nas receitas do cofre: trigo comum, integral e centeio. A força da farinha muda a absorção de água.

### Vínculos no cofre
- [[Fermentação natural]]`,
    },
    "usuario1/notas/Fermentação natural.md": {
      caminho: "usuario1/notas/Fermentação natural.md",
      frontmatter: {
        tipo: "nota",
        ambiente: "usuario1",
        autor: "usuario1",
        criado: "2026-03-02T09:10",
        origem: "obsidian",
      },
      corpo: `# Fermentação natural

## Nas minhas palavras

Meu primeiro fermento ficou ativo em cinco dias. Quero entender a hidratação ideal.

## Complemento da IA

Fermento natural é uma cultura de leveduras e bactérias. Alimentar em intervalos regulares mantém a atividade previsível.

### Vínculos no cofre
- [[Padaria de sábado]]
- [[Farinhas]]`,
    },
    "usuario1/projetos/Padaria de sábado.md": {
      caminho: "usuario1/projetos/Padaria de sábado.md",
      frontmatter: {
        tipo: "projeto",
        ambiente: "usuario1",
        autor: "usuario1",
        criado: "2026-03-10T08:00",
        origem: "obsidian",
      },
      corpo: `# Padaria de sábado

## Nas minhas palavras

Assar pão para a família todo sábado até o fim do ano.

## Complemento da IA

Plano: testar três receitas, anotar hidratação e tempo de forno.

## Próximas ações

- [ ] Comprar farinha integral
- [ ] Registrar a receita do pão de forma
- [x] Alimentar o fermento

### Vínculos no cofre
- [[Fermentação natural]]`,
    },
    "usuario2/notas/Hábitos pequenos.md": {
      caminho: "usuario2/notas/Hábitos pequenos.md",
      frontmatter: {
        tipo: "nota",
        ambiente: "usuario2",
        autor: "usuario2",
        criado: "2026-02-20T07:45",
        origem: "obsidian",
      },
      corpo: `# Hábitos pequenos

## Nas minhas palavras

Caminhar dez minutos depois do almoço virou rotina em três semanas.

## Complemento da IA

Hábitos pequenos tendem a durar mais quando ligados a um gatilho que já existe na rotina.`,
    },
    "usuario3/notas/Plantas de sombra.md": {
      caminho: "usuario3/notas/Plantas de sombra.md",
      frontmatter: {
        tipo: "nota",
        ambiente: "usuario3",
        autor: "usuario3",
        criado: "2026-05-14T17:20",
        origem: "obsidian",
      },
      corpo: `# Plantas de sombra

## Nas minhas palavras

Samambaia e zamioculca seguram bem o canto sem sol da varanda.

## Complemento da IA

Plantas de sombra pedem rega espaçada e substrato leve. Vale combinar a rega com o dia de conferir a despensa, como na rotina da cozinha.`,
    },
  },
};
