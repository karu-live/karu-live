/** Módulo de exemplo da fundação: devolve a saudação do Karu para `nome`. */
export function saudacao(nome: string): string {
  const limpo = nome.trim();
  if (limpo === "") {
    throw new Error("nome vazio");
  }
  return `Olá, ${limpo}! 🦜`;
}
