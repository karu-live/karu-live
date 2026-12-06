---
tipo: nota
ambiente: davi
autor: davi
criado: "2026-10-16T17:45"
origem: obsidian
---

# Postmortem disco cheio

## Nas minhas palavras

O ambiente de laboratório parou de gravar métricas às 18h20. A partição de dados tinha atingido 99 por cento e os alertas olhavam só a pasta principal. Comparei a série de espaço livre com a hora do último arquivo de teste e encontrei uma sequência de exportações repetidas. No dia seguinte revisei a retenção e repeti a simulação com um conjunto descartável. Quero deixar registrado que o ajuste foi no alerta e na retenção, além de anotar o tempo até recuperar a capacidade.

## Complemento da IA

Vincule o alerta de espaço ao horário registrado no incidente. A ficha de observabilidade ajuda a testar se a notificação chega antes da interrupção.

[[davi/areas/homelab|Homelab]] · [[davi/notas/notas-de-observabilidade|Notas de observabilidade]]
