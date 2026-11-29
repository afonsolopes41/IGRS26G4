# US6 – Bloquear utilizadores externos e exigir registo: Acceptance Criteria e Definition of Done

**User story:** Como operador, quero bloquear utilizadores externos e exigir que quem usa o serviço esteja registado, para que só utilizadores de acme.operador usem o ConferenceControl 2.0.

**Requisito (§2 do enunciado):**

- Bloqueio por domínio: "Utilizadores que não pertencem ao domínio acme.operador, ex. com o AoR sip:manel@outro.operador, não podem aceder a nenhuma funcionalidade do serviço. O operador utiliza respostas SIP com o código adequado para estas situações."
- Segurança (melhoria): "O serviço “ConferenceControl 2.0” ser seguro é um objetivo obrigatório para o operador e para o assinante."

## Acceptance Criteria

| # | Regra | Critério | Resultado | Captura |
| --- | --- | --- | --- | --- |
| AC1 | Domínio | REGISTER de utilizador externo (`From` de outro domínio) → 403 Forbidden | ✅ T1 | `captura_register_invite_bloqueados.pcap` |
| AC2 | Domínio | INVITE de utilizador externo para utilizador acme → 403 Forbidden (o ACK seguinte não tem resposta) | ✅ T2 | `captura_register_invite_bloqueados.pcap` |
| AC3 | Registo | INVITE de utilizador acme.operador **sem registo** → 403 Forbidden, mesmo que o destinatário esteja registado | ✅ T4 | `us6_invite_nao_registado_403.pcapng` |
| AC4 | Registo | MESSAGE de utilizador acme.operador **sem registo** → 403 Forbidden, mesmo com o PIN correto (0000) | ✅ T6 | `us6_pin_nao_registado_403.pcapng` |
| AC5 | Registo | Utilizador registado não é afetado: INVITE → 180, 200, ACK, e BYE através do Kamailio | ✅ T7 e T8 | `us6_invite_registado_ok.pcapng` |

## Diagrama de estados

![Diagrama de estados do bloqueio de externos e do registo exigido](US6_estados.png)

## Diagramas de sequência de mensagens

Cada diagrama corresponde a uma captura. A numeração das mensagens recomeça em F1 em cada um.

- **Utilizador externo (F1–F5):** REGISTER e INVITE de `manel@outro.operador`, ambos com 403.
- **INVITE sem registo (F1–F7):** o Joao está registado, a Maria não, e o INVITE recebe 403.
- **MESSAGE sem registo (F1–F4):** a Maria deixa de estar registada e o MESSAGE ao `validar@` recebe 403.
- **Utilizador registado (F1–F12):** a chamada Maria → Joao decorre normalmente. Os `100 Trying` e o BYE final não estão representados.

![Diagrama de sequência: utilizador externo](US6_sequencia_externo.png)

![Diagrama de sequência: INVITE sem registo](US6_sequencia_nao_registado.png)

![Diagrama de sequência: MESSAGE sem registo](US6_sequencia_message.png)

![Diagrama de sequência: utilizador registado](US6_sequencia_registado.png)

## Transações e diálogos

Os REGISTER e o MESSAGE formam **transações não-INVITE** (uma por pedido). Os INVITE bloqueados (T2 e T4) formam **transações INVITE**: o 403 é uma resposta final não-2xx, por isso o **ACK pertence à mesma transação** (mesmo `branch`) e **não é criado diálogo**. O Kamailio não responde ao ACK. A verificação é feita antes das rotas de cada método, por isso o pedido bloqueado nunca chega a `route_register`, `route_invite` ou `route_message`.

No caso do utilizador registado (T7 e T8), o INVITE cria o diálogo com o `200 OK`: `Call-ID: vrpzojdiuludlnb@terminal.maria`, From-tag `jbivp`, To-tag `yommb`. O ACK ao 200 é uma transação nova (T8).

| Transação | Cenário | CSeq | Branch (Via) | Mensagens | Resposta final | Duração no servidor (pedido → resposta) |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | REGISTER externo | 169 | `z9hG4bKrcxknzzi` | F1–F2 (externo) | 403 Forbidden | 11,58 ms |
| T2 | INVITE externo | 554 | `z9hG4bKzjdhoope` | F3–F5 (externo) | 403 Forbidden | 0,39 ms |
| T3 | REGISTER com `expires=0` da Maria (não registada) | 759 | `z9hG4bKqbqxrhox` | F3–F4 (INVITE sem registo) | 404 Not Found | 1,39 ms |
| T4 | INVITE sem registo | 461 | `z9hG4bKkikhzrww` | F5–F7 (INVITE sem registo) | 403 Forbidden | 0,46 ms |
| T5 | REGISTER com `expires=0` da Maria (registada) | 763 | `z9hG4bKyykoifqy` | F1–F2 (MESSAGE sem registo) | 200 OK | 0,26 ms |
| T6 | MESSAGE sem registo | 805 | `z9hG4bKufjytrzs` | F3–F4 (MESSAGE sem registo) | 403 Forbidden | 0,48 ms |
| T7 | INVITE de utilizador registado | 933 INVITE | `z9hG4bKzazaylqy` | F5–F10 (registado) | 200 OK | INVITE → 180: 3,96 ms; INVITE → 200: 2,67 s (tempo até o Joao atender) |
| T8 | ACK ao 200 OK | 933 ACK | `z9hG4bKtocscmym` | F11–F12 (registado) | — (o ACK não tem resposta) | — |

Os REGISTER dos cenários (Joao registado, Maria registada ou desregistada) são a pré-condição de cada caso e estão documentados na US2. Nas capturas também há REGISTER repetidos de 30 em 30 s do Twinkle (por exemplo CSeq 170 a 173 na captura do utilizador externo); têm o mesmo resultado e não estão incluídos.

## Implementação

- **Bloqueio por domínio (AC1 e AC2):** no início de `ksr_request_route`, para todos os métodos exceto o ACK (que não tem resposta): `msg.Method != "ACK" and not is_acme(pv("$fd"))` → `reply(403, "Forbidden")`.
- **Registo obrigatório (AC3 a AC5):** função `caller_registered()` (`registered_uri("location", $fu)`), chamada no início de `route_invite` e `route_message`. Pedidos gerados pelo próprio Kamailio (`$si == $Ri`, ex. MESSAGE ao leader na US9) são aceites. REGISTER e pedidos dentro de diálogo (BYE, ACK) não são afetados.
- **Porquê:** um AoR de `acme.operador` que não esteja registado (por exemplo, inventado) passaria o bloqueio por domínio; passa a exigir-se registo a quem inicia um INVITE ou um MESSAGE.

## Mensagens (capturas reais)

Valores retirados das capturas em `tests/US6/`.

### Utilizador externo (`captura_register_invite_bloqueados.pcap`)

**F1** (captura_register_invite_bloqueados.pcap, pacote 1)
```
REGISTER sip:outro.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.8:5110;rport;branch=z9hG4bKrcxknzzi
Max-Forwards: 70
To: "Manel" <sip:manel@outro.operador>
From: "Manel" <sip:manel@outro.operador>;tag=gsqej
Call-ID: ppdlqhieoegdkmi@terminal.manel
CSeq: 169 REGISTER
Contact: <sip:manel@172.20.0.8:5110>;expires=3600
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F2** (captura_register_invite_bloqueados.pcap, pacote 2)
```
SIP/2.0 403 Forbidden
Via: SIP/2.0/UDP 172.20.0.8:5110;rport=5110;received=172.20.0.8;branch=z9hG4bKrcxknzzi
To: "Manel" <sip:manel@outro.operador>;tag=d7c5775fc8bf047833cfcbc8dda76893.1245a8cb
From: "Manel" <sip:manel@outro.operador>;tag=gsqej
Call-ID: ppdlqhieoegdkmi@terminal.manel
CSeq: 169 REGISTER
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F3** (captura_register_invite_bloqueados.pcap, pacote 9)
```
INVITE sip:maria@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.8:5110;rport;branch=z9hG4bKzjdhoope
Max-Forwards: 70
To: <sip:maria@acme.operador>
From: "Manel" <sip:manel@outro.operador>;tag=wrzlx
Call-ID: glofkrpsdutwjmp@terminal.manel
CSeq: 554 INVITE
Contact: <sip:manel@172.20.0.8:5110>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 249

v=0
o=twinkle 1397518325 680495650 IN IP4 172.20.0.8
s=-
c=IN IP4 172.20.0.8
t=0 0
m=audio 8030 RTP/AVP 8 0 3 101
a=rtpmap:8 PCMA/8000
a=rtpmap:0 PCMU/8000
a=rtpmap:3 GSM/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```

**F4** (captura_register_invite_bloqueados.pcap, pacote 10)
```
SIP/2.0 403 Forbidden
Via: SIP/2.0/UDP 172.20.0.8:5110;rport=5110;received=172.20.0.8;branch=z9hG4bKzjdhoope
To: <sip:maria@acme.operador>;tag=d7c5775fc8bf047833cfcbc8dda76893.3a1ccaa3
From: "Manel" <sip:manel@outro.operador>;tag=wrzlx
Call-ID: glofkrpsdutwjmp@terminal.manel
CSeq: 554 INVITE
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F5** (captura_register_invite_bloqueados.pcap, pacote 11)
```
ACK sip:maria@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.8:5110;rport;branch=z9hG4bKzjdhoope
Max-Forwards: 70
To: <sip:maria@acme.operador>;tag=d7c5775fc8bf047833cfcbc8dda76893.3a1ccaa3
From: "Manel" <sip:manel@outro.operador>;tag=wrzlx
Call-ID: glofkrpsdutwjmp@terminal.manel
CSeq: 554 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

### INVITE sem registo (`us6_invite_nao_registado_403.pcapng`)

Pré-condição: Joao registado (F1–F2); Maria desregistada (F3–F4, 404 porque já não estava registada).

**F1** (us6_invite_nao_registado_403.pcapng, pacote 1)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.8:5100;rport;branch=z9hG4bKuzslvcdw
Max-Forwards: 70
To: "Joao" <sip:joao@acme.operador>
From: "Joao" <sip:joao@acme.operador>;tag=mkrqb
Call-ID: xqqocozqcjxunkd@terminal.joao
CSeq: 647 REGISTER
Contact: <sip:joao@172.20.0.8:5100>;expires=3600
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F2** (us6_invite_nao_registado_403.pcapng, pacote 2)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.8:5100;rport=5100;received=172.20.0.8;branch=z9hG4bKuzslvcdw
To: "Joao" <sip:joao@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.5a8f3582
From: "Joao" <sip:joao@acme.operador>;tag=mkrqb
Call-ID: xqqocozqcjxunkd@terminal.joao
CSeq: 647 REGISTER
Contact: <sip:joao@172.20.0.8:5100>;expires=3600
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F3** (us6_invite_nao_registado_403.pcapng, pacote 3)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKqbqxrhox
Max-Forwards: 70
To: "Maria" <sip:maria@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=govbx
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 759 REGISTER
Contact: <sip:maria@172.20.0.2:5090>;expires=0
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F4** (us6_invite_nao_registado_403.pcapng, pacote 4)
```
SIP/2.0 404 Not Found
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKqbqxrhox
To: "Maria" <sip:maria@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.6b7404c9
From: "Maria" <sip:maria@acme.operador>;tag=govbx
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 759 REGISTER
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F5** (us6_invite_nao_registado_403.pcapng, pacote 9)
```
INVITE sip:joao@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKkikhzrww
Max-Forwards: 70
To: <sip:joao@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=wbwse
Call-ID: nyjpwexlopcvbvg@terminal.maria
CSeq: 461 INVITE
Contact: <sip:maria@172.20.0.2:5090>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 250

v=0
o=twinkle 1187511607 1911754697 IN IP4 172.20.0.2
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

**F6** (us6_invite_nao_registado_403.pcapng, pacote 10)
```
SIP/2.0 403 Forbidden
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKkikhzrww
To: <sip:joao@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.0f32edf0
From: "Maria" <sip:maria@acme.operador>;tag=wbwse
Call-ID: nyjpwexlopcvbvg@terminal.maria
CSeq: 461 INVITE
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F7** (us6_invite_nao_registado_403.pcapng, pacote 11)
```
ACK sip:joao@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKkikhzrww
Max-Forwards: 70
To: <sip:joao@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.0f32edf0
From: "Maria" <sip:maria@acme.operador>;tag=wbwse
Call-ID: nyjpwexlopcvbvg@terminal.maria
CSeq: 461 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

### MESSAGE sem registo (`us6_pin_nao_registado_403.pcapng`)

Pré-condição: Maria desregistada (F1–F2). O MESSAGE leva o PIN correto, por isso o 403 só pode vir da falta de registo.

**F1** (us6_pin_nao_registado_403.pcapng, pacote 3)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKyykoifqy
Max-Forwards: 70
To: "Maria" <sip:maria@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=ltsnk
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 763 REGISTER
Contact: <sip:maria@172.20.0.2:5090>;expires=0
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F2** (us6_pin_nao_registado_403.pcapng, pacote 4)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKyykoifqy
To: "Maria" <sip:maria@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.4cb404c9
From: "Maria" <sip:maria@acme.operador>;tag=ltsnk
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 763 REGISTER
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F3** (us6_pin_nao_registado_403.pcapng, pacote 5)
```
MESSAGE sip:validar@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKufjytrzs
Max-Forwards: 70
To: <sip:validar@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=yquim
Call-ID: kkbbgowbbjzctpk@terminal.maria
CSeq: 805 MESSAGE
Content-Type: text/plain;charset=utf-8
User-Agent: Twinkle/1.11.0-devel
Content-Length: 4

0000
```

**F4** (us6_pin_nao_registado_403.pcapng, pacote 6)
```
SIP/2.0 403 Forbidden
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKufjytrzs
To: <sip:validar@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.042b6e0d
From: "Maria" <sip:maria@acme.operador>;tag=yquim
Call-ID: kkbbgowbbjzctpk@terminal.maria
CSeq: 805 MESSAGE
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

### Utilizador registado (`us6_invite_registado_ok.pcapng`)

Joao e Maria registados (F1–F4); chamada (F5–F12), sem os `100 Trying`.

**F1** (us6_invite_registado_ok.pcapng, pacote 1)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.8:5100;rport;branch=z9hG4bKuzrjahnl
Max-Forwards: 70
To: "Joao" <sip:joao@acme.operador>
From: "Joao" <sip:joao@acme.operador>;tag=lwekp
Call-ID: xqqocozqcjxunkd@terminal.joao
CSeq: 648 REGISTER
Contact: <sip:joao@172.20.0.8:5100>;expires=3600
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F2** (us6_invite_registado_ok.pcapng, pacote 2)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.8:5100;rport=5100;received=172.20.0.8;branch=z9hG4bKuzrjahnl
To: "Joao" <sip:joao@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.21923582
From: "Joao" <sip:joao@acme.operador>;tag=lwekp
Call-ID: xqqocozqcjxunkd@terminal.joao
CSeq: 648 REGISTER
Contact: <sip:joao@172.20.0.8:5100>;expires=3600
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F3** (us6_invite_registado_ok.pcapng, pacote 3)
```
REGISTER sip:acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKbkwzwmqa
Max-Forwards: 70
To: "Maria" <sip:maria@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=ohmms
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 760 REGISTER
Contact: <sip:maria@172.20.0.2:5090>;expires=3600
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F4** (us6_invite_registado_ok.pcapng, pacote 4)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.2:5090;rport=5090;received=172.20.0.2;branch=z9hG4bKbkwzwmqa
To: "Maria" <sip:maria@acme.operador>;tag=b4f516ba9065625c22bc328d471b34f4.e7c004c9
From: "Maria" <sip:maria@acme.operador>;tag=ohmms
Call-ID: baaxtgpjrohkrlt@terminal.maria
CSeq: 760 REGISTER
Contact: <sip:maria@172.20.0.2:5090>;expires=3600
Server: kamailio (6.0.3 (x86_64/linux))
Content-Length: 0
```

**F5** (us6_invite_registado_ok.pcapng, pacote 7)
```
INVITE sip:joao@acme.operador SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKzazaylqy
Max-Forwards: 70
To: <sip:joao@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:maria@172.20.0.2:5090>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 248

v=0
o=twinkle 813539421 522419933 IN IP4 172.20.0.2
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

**F6** (us6_invite_registado_ok.pcapng, pacote 9)
```
INVITE sip:joao@172.20.0.8:5100 SIP/2.0
Record-Route: <sip:172.20.0.3;lr;ftag=jbivp>
Via: SIP/2.0/UDP 172.20.0.3;branch=z9hG4bKa718.93864ad6597f4c93cc5f277aa1be23ef.0
Via: SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKzazaylqy
Max-Forwards: 69
To: <sip:joao@acme.operador>
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:maria@172.20.0.2:5090>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Supported: replaces,norefersub,timer,100rel
User-Agent: Twinkle/1.11.0-devel
Content-Length: 248

v=0
o=twinkle 813539421 522419933 IN IP4 172.20.0.2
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

**F7** (us6_invite_registado_ok.pcapng, pacote 11)
```
SIP/2.0 180 Ringing
Via: SIP/2.0/UDP 172.20.0.3;branch=z9hG4bKa718.93864ad6597f4c93cc5f277aa1be23ef.0,SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKzazaylqy
Record-Route: <sip:172.20.0.3;lr;ftag=jbivp>
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:joao@172.20.0.8:5100>
Server: Twinkle/1.11.0-devel
Content-Length: 0
```

**F8** (us6_invite_registado_ok.pcapng, pacote 12)
```
SIP/2.0 180 Ringing
Via: SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKzazaylqy
Record-Route: <sip:172.20.0.3;lr;ftag=jbivp>
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:joao@172.20.0.8:5100>
Server: Twinkle/1.11.0-devel
Content-Length: 0
```

**F9** (us6_invite_registado_ok.pcapng, pacote 16)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.3;branch=z9hG4bKa718.93864ad6597f4c93cc5f277aa1be23ef.0,SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKzazaylqy
Record-Route: <sip:172.20.0.3;lr;ftag=jbivp>
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:joao@172.20.0.8:5100>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Server: Twinkle/1.11.0-devel
Supported: replaces,norefersub,timer
Content-Length: 201

v=0
o=twinkle 361996839 994422030 IN IP4 172.20.0.8
s=-
c=IN IP4 172.20.0.8
t=0 0
m=audio 8020 RTP/AVP 8 101
a=rtpmap:8 PCMA/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```

**F10** (us6_invite_registado_ok.pcapng, pacote 17)
```
SIP/2.0 200 OK
Via: SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKzazaylqy
Record-Route: <sip:172.20.0.3;lr;ftag=jbivp>
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 INVITE
Contact: <sip:joao@172.20.0.8:5100>
Content-Type: application/sdp
Allow: INVITE,ACK,BYE,CANCEL,OPTIONS,PRACK,REFER,NOTIFY,SUBSCRIBE,INFO,MESSAGE
Server: Twinkle/1.11.0-devel
Supported: replaces,norefersub,timer
Content-Length: 201

v=0
o=twinkle 361996839 994422030 IN IP4 172.20.0.8
s=-
c=IN IP4 172.20.0.8
t=0 0
m=audio 8020 RTP/AVP 8 101
a=rtpmap:8 PCMA/8000
a=rtpmap:101 telephone-event/8000
a=fmtp:101 0-15
a=ptime:20
```

**F11** (us6_invite_registado_ok.pcapng, pacote 18)
```
ACK sip:joao@172.20.0.8:5100 SIP/2.0
Via: SIP/2.0/UDP 172.20.0.2:5090;rport;branch=z9hG4bKtocscmym
Route: <sip:172.20.0.3;lr;ftag=jbivp>
Max-Forwards: 70
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```

**F12** (us6_invite_registado_ok.pcapng, pacote 19)
```
ACK sip:joao@172.20.0.8:5100 SIP/2.0
Via: SIP/2.0/UDP 172.20.0.3;branch=z9hG4bKa718.47563afa561098fa33b8e51a89793cc6.0
Via: SIP/2.0/UDP 172.20.0.2:5090;received=172.20.0.2;rport=5090;branch=z9hG4bKtocscmym
Max-Forwards: 69
To: <sip:joao@acme.operador>;tag=yommb
From: "Maria" <sip:maria@acme.operador>;tag=jbivp
Call-ID: vrpzojdiuludlnb@terminal.maria
CSeq: 933 ACK
User-Agent: Twinkle/1.11.0-devel
Content-Length: 0
```
