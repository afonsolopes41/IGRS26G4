# US15 — Substituto do responsável e fim da conferência pelo servidor

**Responsável:** Afonso Lopes · **Sprint 3** · 3 SP · funcionalidade proposta pelo PO na Sprint Review 1

> *"O leader antes de ir embora tem de dizer quem fica a tomar conta da sala. Quando o leader sai, o servidor é que manda BYE para toda a gente."* — PO, Sprint Review 1

O enunciado assume que o leader é sempre o último a sair. Esta US trata o caso contrário. Seguindo o feedback da Sprint Review 2, **todas as ordens do responsável são dadas com o teclado (DTMF por SIP INFO)**; o servidor só usa SIP MESSAGE para informar.

## 1. Desenho (feito antes do código)

![Sequência](US15_sequencia.png)
![Estados da sala](US15_estados.png)

## 2. Teclas do responsável da sala

| Tecla | Efeito | US |
| --- | --- | --- |
| `#` | aceita o pedido de acesso mais antigo | US10 |
| `*` | rejeita o pedido de acesso mais antigo (603) | US10 |
| `0` | o servidor envia-lhe uma MESSAGE com a lista numerada de quem está na sala: `Na sala: 1 sip:maria@…, 2 sip:joao@…` | US15 |
| `1`–`9` | indica esse participante como substituto; o servidor confirma ao responsável e avisa o substituto por MESSAGE | US15 |

Um número sem participante recebe a MESSAGE `Numero N invalido (tecla 0 para ver a lista)`.

## 3. Comportamento

1. **O responsável sai com substituto.** O BYE segue para o SEMS normalmente. O substituto passa a responsável (`room=>team_owner`) e recebe uma MESSAGE a dizer que agora aprova os pedidos com # e \*. Os pedidos seguintes (US9) vão para ele.
2. **O responsável sai sem substituto.** O servidor fecha a sala:
   - envia BYE a cada participante e ao SEMS (as duas pernas de cada diálogo);
   - responde `480` aos pedidos que ainda estavam à espera da decisão;
   - novos pedidos recebem `480` (US8).
3. **O substituto sai antes do responsável.** A indicação é apagada.

## 4. Como o servidor envia o BYE

- O Kamailio é um proxy: para terminar um diálogo que não é seu, precisa de o conhecer. O módulo `dialog` acompanha cada diálogo da sala de equipa (`dlg_manage()` antes do `t_relay`).
- No `ksr_reply_route`, quando chega o `200 OK` a um INVITE para `team@`, guarda-se `room=>dlg::<AoR> = Call-ID|From-tag|To-tag` e o AoR entra em `room=>members` (por ordem de entrada).
- Para fechar a sala, o Kamailio chama por JSON-RPC interno (`KSR.jsonrpcs.exec`) o comando `dlg.terminate_dlg <Call-ID> <From-tag> <To-tag>`. O módulo dialog envia um BYE para cada lado do diálogo, com o CSeq e a rota corretos.
- Os pedidos suspensos (US9) são retomados com `t_continue` e a decisão `close`, que responde `480`.

## 5. Estado (htable `room`)

| Chave | Valor |
| --- | --- |
| `room=>team_open` / `team_owner` | sala aberta (US7) e quem aprova (leader ou substituto) |
| `room=>members` | AoRs na sala, por ordem de entrada |
| `room=>dlg::<AoR>` | `Call-ID|From-tag|To-tag` do diálogo desse participante |
| `room=>delegate` | substituto indicado com as teclas 1–9 |

## 6. Código

`src/kamailio/app.py`: `route_owner_dtmf` (teclas), `send_member_list`, `choose_delegate`, `on_team_leave`, `ksr_reply_route` (guarda o diálogo), `close_team_room`, `members_except`, `forward_to_team_room` (`dlg_manage`). `src/kamailio/kamailio.cfg`: `loadmodule "dialog"`.

## 7. Testes

| # | Cenário | Esperado | Captura automática |
| --- | --- | --- | --- |
| 1 | Leader carrega 0, depois 1, e sai | lista por MESSAGE; Maria avisada; Maria passa a responsável e aceita o João com # | `tests/US15/automatico/us15_substituto.pcapng` |
| 2 | Responsável sai sem substituto | Kamailio envia BYE à Maria, ao João e ao SEMS | `tests/US15/automatico/us15_bye_todos.pcapng` |
| 3 | Pedido pendente quando a sala fecha | `480` | `tests/US15/automatico/us15_pendente.pcapng` |
| 4 | Tecla 7 sem participante | MESSAGE "Numero 7 invalido" | (testes automáticos) |

As capturas com o Twinkle e o EdgeShark ficam em `tests/US15/twinkle/`. Os testes automáticos (`tests/automaticos/`) correm o Kamailio real com terminais SIP simulados: Sprint 1 e Sprint 2 + US15 passam todos.
