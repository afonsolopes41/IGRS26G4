
# US5 – Sala de Conferências Comum

**User story:** Como colaborador do domínio acme.operador, quero entrar e sair de uma sala de conferências comum, para comunicar com outros colaboradores.

**Requisito (§2 do enunciado):** Os pedidos de início e fim de sessão dos utilizadores do domínio acme.operador devem ser encaminhados para o servidor de conferências. Os utilizadores externos devem ser rejeitados.

## Implementação

A sala comum tem o endereço SIP `sip:common@acme.operador`.

No ficheiro `src/kamailio/app.py`, a função `route_invite()` identifica os pedidos INVITE destinados à sala comum.

Quando o pedido tem o destino correto, a função `forward_to_conference("common")` encaminha-o para o servidor SEMS.

O bloqueio de utilizadores externos é realizado pela US6, antes do encaminhamento para a conferência.

Os pedidos dentro de uma sessão estabelecida são tratados pelo mecanismo de encaminhamento SIP já existente.

## Acceptance Criteria

| # | Critério | Resultado |
| --- | --- | --- |
| AC1 | Maria consegue entrar na sala comum | ✅ T1 |
| AC2 | João consegue entrar na mesma sala e permanecer ligado simultaneamente | ✅ T2 |
| AC3 | Os dois participantes apresentam tráfego RTP bidirecional com o SEMS | ✅ T2 |
| AC4 | A saída do João não termina a sessão da Maria | ✅ T3 |
| AC5 | Utilizador externo (Manel) recebe 403 Forbidden | ✅ T4 |
| AC6 | A rejeição do Manel não interrompe os restantes participantes | ✅ T4 |

## Testes realizados

### T1 – Entrada na sala comum

Maria envia um INVITE para `sip:common@acme.operador`.

O SEMS aceita a chamada e a sessão fica estabelecida.

### T2 – Dois participantes

Maria e João ligam simultaneamente para a sala comum.

Ambos conseguem permanecer na conferência.

Foi confirmado tráfego RTP bidirecional entre Maria e SEMS e entre João e SEMS.

### T3 – Saída individual

João termina a chamada através de BYE.

Maria permanece ligada à conferência e consegue terminar posteriormente a sua própria sessão.

### T4 – Rejeição de utilizador externo

Com Maria e João na sala, Manel (`manel@outro.operador`) tenta entrar na conferência.

O Kamailio responde com `403 Forbidden`.

Maria e João permanecem ligados.

## Capturas Wireshark

As capturas encontram-se em `tests/US5/`:

- `US5_Sala_Comum.pcapng` – entrada na conferência e tráfego RTP dos participantes.
- `US5_Acesso_Externo_403.pcapng` – tentativa de acesso externo e resposta 403 Forbidden.

## Diagramas e transações

A documentar com base nas capturas reais:

- Diagrama de estados.
- Diagrama de sequência SIP.
- Connection State View.
- Identificadores das transações e dos diálogos.
- Duração das transações e dos diálogos.
