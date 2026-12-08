# US8 – Sala de equipa fechada: Acceptance Criteria e Definition of Done
 
**User story:** Como colaborador, quero ser informado de que a sala de equipa está fechada, para tentar mais tarde.
 
**Requisito (§2 do enunciado):** "Caso o chefe de equipa ainda não tenha 'aberto' a sala, é recebida uma resposta SIP indicando que o serviço está temporariamente indisponível."
 
**Pré-condição:** utilizador do domínio `acme.operador` registado (ver US2) e sala de equipa fechada (`team_open` inexistente).
 
## Acceptance Criteria
 
| # | Critério | Resultado |
| --- | --- | --- |
| AC1 | INVITE de utilizador acme para `team@acme.operador` com a sala fechada (`team_open` inexistente) → 480 Temporarily Unavailable | ✅ T1 |
 
## Diagrama de estados
 
A sala de equipa tem dois estados, FECHADA e ABERTA. Este caso é a transição de **FECHADA** com um INVITE de quem não é o leader (`From != leader / 480`): a sala continua FECHADA. O diagrama é o da sala, partilhado com a US7.
 
![Diagrama de estados da sala de equipa](us8_estados.png)
 
## Diagrama de sequência
 
O diagrama foi elaborado **antes** da captura, deduzindo o comportamento do enunciado. A Maria liga para `team@` com a sala fechada (F1), recebe 480 (F2) e envia o ACK (F3). O servidor de conferências (SEMS) não é contactado. Não há troca de media, por isso não há Connection State View.
 
![Diagrama de sequência da chamada para a sala de equipa fechada](us8_sequencia.png)
 
## Transações e diálogos
 
O INVITE bloqueado forma **uma transação INVITE** (T1): o 480 é uma resposta final não-2xx, por isso o **ACK pertence à mesma transação** (mesmo `branch`, `z9hG4bKmyzrmxsx`) e **não é criado diálogo** (o To-tag existe, mas não há diálogo). A resposta é dada sem estado (`sl.send_reply()`), por isso não há `100 Trying`, e o Kamailio não responde ao ACK.
 
| Transação | Cenário | CSeq | Branch (Via) | Mensagens | Resposta final | Duração no servidor (pedido → resposta) |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | INVITE para `team@` com a sala fechada | 801 INVITE | `z9hG4bKmyzrmxsx` | F1–F3 | 480 Temporarily Unavailable | 1,90 ms |
 
Do lado do UA, a transação cliente do INVITE fica à espera após o ACK (Timer D, no mínimo 32 s em UDP) antes de terminar.
 
## Mensagens esperadas (antes da captura)
 
Valores ilustrativos (IPs, tags, branch e Call-ID), como no exemplo do enunciado. Servem para comparar com as mensagens reais da secção seguinte.
 
**F1** (esperada)
```
INVITE sip:team@acme.operador SIP/2.0
Via: SIP/2.0/UDP 192.168.1.2:5062;branch=1
From: <sip:maria@acme.operador>;tag=Tag301
To: <sip:team@acme.operador>
Contact: <sip:maria@192.168.1.2:5062>
Call-ID: 8-2316
CSeq: 1 INVITE
<SDP Maria>
```
 
**F2** (esperada)
```
SIP/2.0 480 Temporarily Unavailable
Via: SIP/2.0/UDP 192.168.1.2:5062;branch=1
From: <sip:maria@acme.operador>;tag=Tag301
To: <sip:team@acme.operador>;tag=Tag333
Call-ID: 8-2316
CSeq: 1 INVITE
```
 
**F3** (esperada)
```
ACK sip:team@acme.operador SIP/2.0
Via: SIP/2.0/UDP 192.168.1.2:5062;branch=1
From: <sip:maria@acme.operador>;tag=Tag301
To: <sip:team@acme.operador>;tag=Tag333
Call-ID: 8-2316
CSeq: 1 ACK
```
 
## Mensagens reais (captura)
 
Valores retirados da captura em `tests/US8/` (`us8_captura.pcap`).
 
**F1** (us8_captura.pcap)
```
INVITE sip:team@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKmyzrmxsx
Max-Forwards: 70
To: <sip:team@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=pamzo
Call-ID: hmwoqyugreuebkn@terminal.maria
CSeq: 801 INVITE
Contact: <sip:maria@172.20.0.2:5090>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 249
 
v=0
o=twinkle 827905837 1981188587 IN IP4 172.20.0.2
s=-
c=IN IP4 172.20.0.2
t=0 0
m=audio 8010 RTP/AVP 8 0 3 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:3 GSM/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```
 
**F2** (us8_captura.pcap)
```
SIP/2.0 480 Temporarily Unavailable
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKmyzrmxsx
To: <sip:team@acme.operador>;tag=fda54ab696e3dd97506fc8de959215eb.69d4f28b
From: "Maria" <sip:maria@acme.operador>;tag=pamzo
Call-ID: hmwoqyugreuebkn@terminal.maria
CSeq: 801 INVITE
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```
 
**F3** (us8_captura.pcap)
```
ACK sip:team@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKmyzrmxsx
Max-Forwards: 70
To: <sip:team@acme.operador>;tag=fda54ab696e3dd97506fc8de959215eb.69d4f28b
From: "Maria" <sip:maria@acme.operador>;tag=pamzo
Call-ID: hmwoqyugreuebkn@terminal.maria
CSeq: 801 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
 
