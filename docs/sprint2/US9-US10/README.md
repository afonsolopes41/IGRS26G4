# US9 + US10 — Aprovação de pedidos de acesso à sala de equipa

**Responsável:** Afonso Lopes · **Sprint 2** · US9 (8 SP) + US10 (5 SP)

> *"Caso o chefe de equipa já tenha 'aberto' a sala, o serviço envia para o chefe de equipa uma mensagem escrita indicando que um utilizador (identificado pelo seu AoR) pretende aceder à sala da equipa. A esta mensagem o chefe de equipa deverá responder usando o teclado: aceita o pedido carregando na tecla #, o pedido é enviado para o servidor de conferências; rejeita carregando na tecla \*, o utilizador recebe uma resposta indicando que o serviço é recusado."* — enunciado

## 1. Desenho (feito antes do código)

| Diagrama | Ficheiro |
| --- | --- |
| Sequência: pedido aceite (#) | `US9_US10_sequencia_aceitar.png` |
| Sequência: pedido rejeitado (\*) | `US9_US10_sequencia_rejeitar.png` |
| Estados de um pedido de acesso | `US9_US10_estados.png` |

![Aceitar](US9_US10_sequencia_aceitar.png)
![Rejeitar](US9_US10_sequencia_rejeitar.png)
![Estados](US9_US10_estados.png)

**Porque é que os diagramas são comuns às duas US:** a US9 (pedido e aviso ao leader) e a US10 (decisão do leader) são duas metades da **mesma transação INVITE**: a US9 suspende-a e a US10 retoma-a. Um diagrama só da US9 acabaria com o INVITE pendurado, sem resposta final; um só da US10 começaria a meio, sem se ver de onde vem o pedido. Por isso há um diagrama por **cenário** (aceitar e rejeitar), e em cada um a zona azul é a US9 e a zona amarela a US10:

| Passos do diagrama "aceitar" | US |
| --- | --- |
| 1–4: INVITE, 100 Trying, t_suspend, MESSAGE ao leader | US9 |
| 5–11: INFO com a tecla, t_continue, INVITE ao SEMS, 200 OK, ACK | US10 |

## 2. Decisões de desenho

**O INVITE fica em espera (`t_suspend`).** O pedido do colaborador não pode ser respondido enquanto o leader não decide. O Kamailio cria a transação (`t_newtran`), responde `100 Trying` (o terminal deixa de retransmitir) e suspende-a. Guarda o identificador da transação (`$T(id_index)`, `$T(id_label)`) na htable `pending`. Quando o leader decide, `t_continue` retoma exatamente essa transação. Por isso o colaborador recebe a resposta final (200 ou 603) no **mesmo** INVITE que enviou.

**A mensagem ao leader é um pedido novo do Kamailio.** O Kamailio age como UAC (módulo `uac`, `uac_req_send`) e envia uma SIP MESSAGE `From: sip:team@acme.operador`. Como outbound proxy usa-se o próprio Kamailio, que faz `lookup` do leader e a encaminha. É uma transação independente do INVITE suspenso.

**A tecla chega por SIP INFO.** As teclas (DTMF) podem viajar de três formas: no áudio, como eventos RTP (RFC 4733) ou num pedido SIP INFO. O áudio e os eventos RTP vão diretamente do terminal para o SEMS e **não passam pelo Kamailio**. O SIP INFO é um pedido SIP dentro do diálogo leader ↔ SEMS e, como o Kamailio fez `record_route`, passa por ele. Por isso os terminais têm `dtmf_transport=info` (Twinkle) e o Kamailio:
- reconhece um INFO com `To: team@` vindo do responsável da sala;
- lê o corpo `application/dtmf-relay` (`Signal=#` ou `Signal=*`);
- responde `200 OK` ao INFO, que não segue para o SEMS;
- retoma o pedido mais antigo da fila.

**Alternativa por texto.** O leader também pode responder com uma MESSAGE para `team@acme.operador` com `#` ou `*`, ou com `# sip:maria@acme.operador` para escolher o pedido. Serve de recurso se o terminal não enviar INFO.

**Estado partilhado em htable.** O Kamailio corre com 4 processos (`children=4`), e o INVITE, a MESSAGE e o INFO podem ser tratados por processos diferentes. Variáveis Python não são partilhadas entre processos; a htable é.

| Chave | Valor |
| --- | --- |
| `pending=><AoR>` | `index:label` da transação suspensa |
| `pending=>queue` | AoRs à espera, por ordem de chegada |
| `pending=>decision::<index>:<label>` | `#` ou `*`, lido ao retomar |
| `room=>team_open`, `room=>team_owner` | sala aberta (US7) e quem aprova (o leader, ou o substituto da US15) |
| `kpi=>team_requests_accepted` / `_rejected` | contadores para os KPIs (US11) |

## 3. Transações e diálogos

| Mensagem | Transação | Diálogo |
| --- | --- | --- |
| INVITE colaborador → team@ | INVITE (suspensa e retomada) | cria o diálogo colaborador ↔ SEMS se for aceite |
| MESSAGE Kamailio → leader | MESSAGE nova (Kamailio é UAC) | nenhum |
| INFO leader → Kamailio | INFO, dentro do diálogo leader ↔ SEMS | diálogo já existente (tem To-tag) |
| 603 Decline + ACK | fecha a transação INVITE | não chega a existir diálogo |

## 4. Respostas

| Situação | Resposta |
| --- | --- |
| Pedido recebido, à espera do leader | `100 Trying` |
| Leader carrega # | INVITE segue para o SEMS → `200 OK` |
| Leader carrega \* | `603 Decline` (serviço recusado) |
| Leader não está registado | `480 Temporarily Unavailable` |
| MESSAGE do leader sem pedidos pendentes | `404 No Pending Request` |
| MESSAGE do leader com outro texto | `488 Not Acceptable Here` |

## 5. Código

`src/kamailio/app.py`:
- `route_team_invite` → `request_owner_approval` (US9)
- `route_owner_dtmf`, `route_owner_message`, `decide`, `resume_team_invite` (US10)
- helpers `send_message`, `dtmf_key`, `list_*`

Terminais: `config/terminais/*.cfg` → `dtmf_transport=info`.

## 6. Testes

| # | Cenário | Esperado | Captura |
| --- | --- | --- | --- |
| 1 | Maria pede, leader carrega # | MESSAGE ao leader, INFO `Signal=#`, Maria `200 OK` e entra no SEMS | `tests/US9-US10/us9_us10_aceitar.pcapng` |
| 2 | João pede, leader carrega \* | INFO `Signal=*`, João `603 Decline` | `tests/US9-US10/us9_us10_rejeitar.pcapng` |
| 3 | Leader responde por MESSAGE "#" | `200 OK` à MESSAGE, pedido aceite | `tests/US9-US10/us10_message.pcapng` |
| 4 | Leader não registado | `480` | `tests/US9-US10/us9_leader_offline.pcapng` |

**Testes automáticos:** cada cenário foi corrido com o Kamailio real e terminais SIP simulados (`tests/sprint2_automaticos/`). As capturas desses testes estão em `tests/US9-US10/automatico/`. Incluem também "sem pedidos → 404" e "texto inválido → 488". As capturas da tabela acima são feitas com o Twinkle e o EdgeShark no ambiente Docker. A regressão do Sprint 1 (US1–US6) também passa.
