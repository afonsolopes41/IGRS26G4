# US7 – Leader abre e fecha a sala de equipa: Acceptance Criteria e Definition of Done
 
**User story:** Como team leader, quero abrir e fechar a sala de equipa, para controlar quando a equipa reúne.
 
**Requisito (§2 do enunciado):** "Pedidos de inicio de sessão do chefe de equipa (...) deverão ser enviados para o servidor de conferências. Isto é, este utilizador "abre" esta sala." / "É assumido que o chefe de equipa é sempre o último a abandonar a sala."
 
## Acceptance Criteria
 
| # | Critério | Resultado |
| --- | --- | --- |
| AC1 | INVITE do leader para `sip:team@acme.operador` → servidor de conferências; após `200 OK`, a room é criada (`team_open = 1` e `team_owner` = AoR do leader) | ✅ T1 e T2 (encaminhamento) ·  room por provar |
| AC2 | BYE do leader → servidor de conferências; a room é apagada (`team_open` e `team_owner` deixam de existir) | ✅ T3 (encaminhamento) ·  room por provar |
 
## Diagrama de estados
 
![Diagrama de estados da sala de equipa](us7_estados.png)
 
## Diagrama de sequência e Connection State View
 
O diagrama foi elaborado **antes** das capturas, com valores simbólicos e o comportamento deduzido do enunciado e da captura da sala comum (US5), e atualizado depois com os valores reais. Mostra o leader (UA1) a abrir a sala através do Kamailio (proxy) e do SEMS (focus), e a fechá-la (F1–F10). Os registos (pré-condição) e o `100 Trying` não estão representados.
 
![Diagrama de sequência e Connection State View do leader a abrir e fechar a sala](us7_sequencia_connection_state_view.png)
 
| Diagrama | F1 | F2 | F3 | F4 | F5 | F6 | F7 | F8 | F9 | F10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Captura | aberta #3 | aberta #5 | aberta #6 | aberta #7 | aberta #8 | aberta #9 | fechada #1 | fechada #2 | fechada #3 | fechada #4 |
 
Estados da ligação:
- **connecting (após F4):** o SEMS já respondeu `200 OK`, falta o ACK. A room é criada neste ponto.
- **established (após F6):** RTP direto entre o leader (`172.20.0.6:8000`) e o SEMS (`172.20.0.3:1024`), segundo o SDP. O Kamailio é proxy e não passa pelo media.
- **terminated (após F10):** ligação terminada. A room é apagada em F7, com o BYE do leader.
 
O RTP não aparece nas capturas, porque foram feitas no contentor do Kamailio, que não vê o media; o caminho direto deduz-se do SDP, que o Kamailio não altera.
 
## Transações e diálogos
 
**Diálogo #1** (leader ↔ SEMS, através do Kamailio): `Call-ID: eixigqdkskeyxoz@terminal.leader`, From-tag `ueocb`, To-tag `01828A51-6B15A00B00051D10-B175E6C0` (gerada pelo SEMS). Fica estabelecido com o `200 OK` ao INVITE (F3–F4) e termina com o BYE (F7–F10). Duração: **59,3 s** (do `200 OK` ao BYE do leader). O Kamailio fica no caminho da sinalização através do `Record-Route: <sip:172.20.0.4;lr;ftag=ueocb>`, e o ACK e o BYE seguem por ele através do `Route`.
 
**A room (htable):** é criada quando o `200 OK` do SEMS ao INVITE do leader passa no Kamailio (F4) e apagada quando o BYE do leader chega (F7). Por construção, existe durante o diálogo.
 
**Pré-condição:** o REGISTER do leader (pacotes 1 e 2 de `us7_aberta_captura.pcap`) é uma transação não-INVITE sem diálogo, documentada na US2. Sem registo, a US6 devolve 403 e a sala não abre.
 
| Transação | Cenário | CSeq | Branch (Via, lado UA1) | Mensagens | Resposta final | Duração no servidor (pedido → resposta) |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | INVITE do leader para `team@` | 686 INVITE | `z9hG4bKngqsphkn` | F1–F4 | 200 OK | INVITE → 100: 1,92 ms; INVITE → 200: 6,98 ms |
| T2 | ACK ao 200 OK | 686 ACK | `z9hG4bKrnuzwneg` | F5–F6 | — (o ACK não tem resposta) | — |
| T3 | BYE do leader | 687 BYE | `z9hG4bKvjbkohrc` | F7–F10 | 200 OK | 1,57 ms |
 
As transações T1 a T3 correspondem a Transaction #1, #2 e #3 do Connection State View. O Kamailio gera um `branch` próprio para cada pedido que reencaminha ao SEMS (F2: `z9hG4bKb6de.52e74a…`, F6: `z9hG4bKb6de.a5d12b…`, F8: `z9hG4bKc6de.58d7b1…`). Por isso, cada pedido do leader corresponde a duas transações, uma de cada lado do proxy; a tabela mostra a do lado do leader.

## Mensagens esperadas (deduzidas antes das capturas)
 
Elaboradas antes do teste, com valores simbólicos (`leader`, `kamailio`, `sems`, `Tag1`, `C1`, `branch=1`…), a partir do enunciado e do comportamento do SEMS na sala comum (US5). Não incluem os `100 Trying`.
 
```
F1: INVITE sip:team@acme.operador SIP/2.0
    Via: SIP/2.0/UDP leader:5060;branch=1
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>
    Contact: <sip:leader@leader:5060>
    Call-ID: C1
        <SDP Leader>
F2: INVITE sip:team@sems:5050 SIP/2.0
    Record-Route: <sip:kamailio;lr;ftag=Tag1>
    Via: SIP/2.0/UDP kamailio;branch=11
    Via: SIP/2.0/UDP leader:5060;branch=1
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>
    Contact: <sip:leader@leader:5060>
    Call-ID: C1
        <SDP Leader>
F3: SIP/2.0 200 OK
    Record-Route: <sip:kamailio;lr;ftag=Tag1>
    Via: SIP/2.0/UDP kamailio;branch=11
    Via: SIP/2.0/UDP leader:5060;branch=1
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Contact: <sip:sems:5050;transport=udp>
    Call-ID: C1
        <SDP SEMS>
F4: SIP/2.0 200 OK
    Record-Route: <sip:kamailio;lr;ftag=Tag1>
    Via: SIP/2.0/UDP leader:5060;branch=1
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Contact: <sip:sems:5050;transport=udp>
    Call-ID: C1
        <SDP SEMS>
F5: ACK sip:sems:5050;transport=udp SIP/2.0
    Via: SIP/2.0/UDP leader:5060;branch=2
    Route: <sip:kamailio;lr;ftag=Tag1>
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
F6: ACK sip:sems:5050;transport=udp SIP/2.0
    Via: SIP/2.0/UDP kamailio;branch=12
    Via: SIP/2.0/UDP leader:5060;branch=2
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
F7: BYE sip:sems:5050;transport=udp SIP/2.0
    Via: SIP/2.0/UDP leader:5060;branch=3
    Route: <sip:kamailio;lr;ftag=Tag1>
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
F8: BYE sip:sems:5050;transport=udp SIP/2.0
    Via: SIP/2.0/UDP kamailio;branch=13
    Via: SIP/2.0/UDP leader:5060;branch=3
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
F9: SIP/2.0 200 OK
    Via: SIP/2.0/UDP kamailio;branch=13
    Via: SIP/2.0/UDP leader:5060;branch=3
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
F10: SIP/2.0 200 OK
    Via: SIP/2.0/UDP leader:5060;branch=3
    From: <sip:leader@acme.operador>;tag=Tag1
    To: <sip:team@acme.operador>;tag=Tag2
    Call-ID: C1
```
 
Confirmado nas capturas reais (secção seguinte):
 
- O SEMS responde com `200 OK` direto, sem `180 Ringing` (F3).
- O `Contact` do SEMS é `sip:<ip>:5050;transport=udp`, e o ACK e o BYE usam-no como Request-URI (F5 e F7).
- O Kamailio fica no caminho com `Record-Route` (F2, F3 e F4) e `Route` (F5 e F7).
- O ACK e o BYE são transações novas, cada uma com o seu `branch`, e o Kamailio acrescenta o seu próprio `Via` ao reencaminhar.
- O SDP não é alterado pelo Kamailio.
 
## Mensagens (capturas reais)
 
Valores retirados das capturas em `tests/US7/` (abrir: `us7_aberta_captura.pcap`; fechar: `us7_fechada_captura.pcap`).
 
### Pré-condição: registo do leader
 
**R1** (us7_aberta_captura.pcap, pacote 1)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.6:5080;rport;branch=z9hG4bKldddgrsw
Max-Forwards: 70
To: "Leader" <sip:leader@acme.operador>
From: "Leader" <sip:leader@acme.operador>;tag=qnfww
Call-ID: niewtubafuenibv@terminal.leader
CSeq: 115 REGISTER
Contact: <sip:leader@172.20.0.6:5080>;expires=3600
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
**R2** (us7_aberta_captura.pcap, pacote 2)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.6:5080;rport=5080;received=172.20.0.6;branch=z9hG4bKldddgrsw
To: "Leader" <sip:leader@acme.operador>;tag=d4b020728679fc4cb3edd8a288235871.2218c2fc
From: "Leader" <sip:leader@acme.operador>;tag=qnfww
Call-ID: niewtubafuenibv@terminal.leader
CSeq: 115 REGISTER
Contact: <sip:leader@172.20.0.6:5080>;expires=3600
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```
 
### Leader abre a sala (F1–F6)
 
**F1** (us7_aberta_captura.pcap, pacote 3)
```
INVITE sip:team@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.6:5080;rport;branch=z9hG4bKngqsphkn
Max-Forwards: 70
To: <sip:team@acme.operador>
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 INVITE
Contact: <sip:leader@172.20.0.6:5080>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 247
 
v=0
o=twinkle 70047419 406409583 IN IP4 172.20.0.6
s=-
c=IN IP4 172.20.0.6
t=0 0
m=audio 8000 RTP/AVP 8 0 3 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:3 GSM/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```
 
**F2** (us7_aberta_captura.pcap, pacote 5)
```
INVITE sip:team@sems:5050 SIP/2.0
Record-Route: <sip:172.20.0.4;lr;ftag=ueocb>
Via: SIP/2.0/UDP 172.20.0.4;branch=z9hG4bKb6de.52e74a0c1e04548f9c8a5b71923aced1.0
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKngqsphkn
Max-Forwards: 69
To: <sip:team@acme.operador>
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 INVITE
Contact: <sip:leader@172.20.0.6:5080>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 247
 
v=0
o=twinkle 70047419 406409583 IN IP4 172.20.0.6
s=-
c=IN IP4 172.20.0.6
t=0 0
m=audio 8000 RTP/AVP 8 0 3 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:3 GSM/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```
 
**F3** (us7_aberta_captura.pcap, pacote 6)
```
SIP/2.0 200 OK
Record-Route: <sip:172.20.0.4;lr;ftag=ueocb>
Via: SIP/2.0/UDP 172.20.0.4;branch=z9hG4bKb6de.52e74a0c1e04548f9c8a5b71923aced1.0
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKngqsphkn
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 INVITE
Server: Sip Express Media Server (2.1.0 (x86_64/Linux))
Contact: <sip:172.20.0.3:5050;transport=udp>
Content-Type: application/sdp
Content-Length: 244
 
v=0
o=sems 290201166 1322595585 IN IP4 172.20.0.3
s=sems
c=IN IP4 172.20.0.3
t=0 0
m=audio 1024 RTP/AVP 8 0 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=sendrecv
a=direction:both
```
 
**F4** (us7_aberta_captura.pcap, pacote 7)
```
SIP/2.0 200 OK
Record-Route: <sip:172.20.0.4;lr;ftag=ueocb>
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKngqsphkn
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 INVITE
Server: Sip Express Media Server (2.1.0 (x86_64/Linux))
Contact: <sip:172.20.0.3:5050;transport=udp>
Content-Type: application/sdp
Content-Length: 244
 
v=0
o=sems 290201166 1322595585 IN IP4 172.20.0.3
s=sems
c=IN IP4 172.20.0.3
t=0 0
m=audio 1024 RTP/AVP 8 0 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=sendrecv
a=direction:both
```
 
**F5** (us7_aberta_captura.pcap, pacote 8)
```
ACK sip:172.20.0.3:5050;transport=udp SIP/2.0
Via: SIP/2.0/UDP 172.20.0.6:5080;rport;branch=z9hG4bKrnuzwneg
Route: <sip:172.20.0.4;lr;ftag=ueocb>
Max-Forwards: 70
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
**F6** (us7_aberta_captura.pcap, pacote 9)
```
ACK sip:172.20.0.3:5050;transport=udp SIP/2.0
Via: SIP/2.0/UDP 172.20.0.4;branch=z9hG4bKb6de.a5d12be478b01f22df16e4c6e64db6e7.0
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKrnuzwneg
Max-Forwards: 69
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 686 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
### Leader fecha a sala (F7–F10)
 
**F7** (us7_fechada_captura.pcap, pacote 1)
```
BYE sip:172.20.0.3:5050;transport=udp SIP/2.0
Via: SIP/2.0/UDP 172.20.0.6:5080;rport;branch=z9hG4bKvjbkohrc
Route: <sip:172.20.0.4;lr;ftag=ueocb>
Max-Forwards: 70
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 687 BYE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
**F8** (us7_fechada_captura.pcap, pacote 2)
```
BYE sip:172.20.0.3:5050;transport=udp SIP/2.0
Via: SIP/2.0/UDP 172.20.0.4;branch=z9hG4bKc6de.58d7b16ecc389249eeb54f7d4f3e6f66.0
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKvjbkohrc
Max-Forwards: 69
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 687 BYE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
**F9** (us7_fechada_captura.pcap, pacote 3)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.4;branch=z9hG4bKc6de.58d7b16ecc389249eeb54f7d4f3e6f66.0
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKvjbkohrc
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 687 BYE
Server: Sip Express Media Server (2.1.0 (x86_64/Linux))
Content-Length: 0
```
 
**F10** (us7_fechada_captura.pcap, pacote 4)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.6:5080;received=172.20.0.6;rport=5080;branch=z9hG4bKvjbkohrc
To: <sip:team@acme.operador>;tag=01828A51-6B15A00B00051D10-B175E6C0
From: "Leader" <sip:leader@acme.operador>;tag=ueocb
Call-ID: eixigqdkskeyxoz@terminal.leader
CSeq: 687 BYE
Server: Sip Express Media Server (2.1.0 (x86_64/Linux))
Content-Length: 0
```
 


