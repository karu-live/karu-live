# ADR 003: login por pessoa (convite, senha, sessão e rede)

- **Status:** aceito (reescrito em 05/12/2026)

## Contexto

Para abrir o Karu na rede (Tailscale ou HTTPS) e para registrar **quem fez o quê**, cada pessoa
precisa entrar. O login não cria privacidade entre membros (ADR 002). A raiz da confiança é quem
tem o terminal da máquina onde o Karu roda.

## Decisão

- **Senha por pessoa**, guardada só como hash Argon2id em `_karu/credenciais.json`, dentro do cofre
  (vale em todas as máquinas que o sincronizam). Mínimo de 10 e máximo de 256 caracteres.
- **Convite de uso único**, válido por 7 dias, também guardado só como hash. `karu init` gera um por
  pessoa e mostra o código uma vez; `karu convite <id>` gera outro e invalida a senha e os convites
  anteriores. Recuperar senha é um ato de quem tem o terminal.
- **Geração:** cada pessoa tem um contador no arquivo de credenciais, que sobe a cada convite e a
  cada senha nova. A sessão morre quando a geração muda, em qualquer máquina.
- **Sessão:** token de 32 bytes; o servidor guarda só o hash, em estado **local fora do cofre**
  (`--estado`). "Lembrar este aparelho" dura 30 dias; sem ele, a sessão vale até 12 h. Cookie
  `HttpOnly`, `SameSite=Strict`, `Secure` com HTTPS.
- **Padrão é negar:** tudo sob `/api/` exige sessão, exceto uma lista explícita de rotas públicas.
  Uma rota nova esquecida fica protegida.
- **Abuso:** `Origin` obrigatório e igual ao `Host` em qualquer método que muda estado; 5 erros por
  minuto por par pessoa+IP e por IP, com espera que dobra até 15 minutos; mensagens genéricas;
  corpo de até 8 KiB.
- **Rede:** `--rede tailscale` ou `--rede https`; qualquer outra forma é recusada, e os dois modos só
  sobem com pelo menos uma pessoa com senha. Sem `--rede`, o servidor escuta só em `127.0.0.1`.
- **Convite gerado por outra pessoa:** uma pessoa logada pode ajudar outra a voltar a entrar,
  informando a **própria senha atual**. O convite não invalida a senha da pessoa-alvo, fica
  registrado em `_karu/convites-gerados.json` (sem o código) e a pessoa-alvo é avisada.

## Consequências

- O primeiro acesso de um cofre novo acontece em `127.0.0.1`, antes de abrir a rede.
- O limite por par pessoa+IP evita trancar alguém fora do próprio cofre, mas não barra tentativas
  espalhadas por muitos IPs. A defesa nesse caso é a senha mínima e o Argon2id.
- Nenhuma rota pública revela quem existe: pessoa inexistente, sem senha ou com senha errada recebe
  a mesma mensagem e gasta o mesmo custo de hash.
- As sessões ficam num arquivo local: reiniciar o servidor não derruba ninguém; apagar o arquivo, sim.
