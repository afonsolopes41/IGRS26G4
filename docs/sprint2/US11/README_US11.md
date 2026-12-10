# US11 — KPIs e Monitorização de Conferências

## 1. Objetivo

A US11 tem como objetivo implementar indicadores de desempenho (KPIs) no sistema **ConferenceControl 2.0**, permitindo monitorizar registos SIP, acessos proibidos e o funcionamento das conferências.

Os KPIs são armazenados em memória no Kamailio, através do módulo `htable`, e atualizados automaticamente durante o processamento das mensagens SIP.

## 2. KPIs implementados

Foram implementados seis KPIs:

| KPI | Descrição |
|---|---|
| `successful_registrations` | Número de registos SIP bem-sucedidos, excluindo desregistos. |
| `forbidden_accesses` | Número de pedidos SIP rejeitados com `403 Forbidden`. |
| `total_conferences` | Número de conferências iniciadas com sucesso. |
| `failed_conferences` | Número de falhas técnicas ao iniciar conferências. |
| `team_requests_accepted` | Número de pedidos de entrada na sala de equipa aceites e concluídos com sucesso. |
| `team_requests_rejected` | Número de pedidos de entrada rejeitados pelo responsável da sala de equipa. |

### 2.1. Registos bem-sucedidos

O KPI `successful_registrations` aumenta quando o Kamailio processa com sucesso um pedido `REGISTER`.

Os pedidos de desregisto (`Expires: 0`) não são contabilizados.

### 2.2. Acessos proibidos

O KPI `forbidden_accesses` aumenta quando o Kamailio rejeita um pedido SIP com `403 Forbidden`.

Inclui, por exemplo, pedidos provenientes de utilizadores de domínios externos, como `manel@outro.operador`.

O contador contabiliza **pedidos SIP rejeitados**, e não utilizadores únicos ou tentativas manuais distintas.

### 2.3. Total de conferências

O KPI `total_conferences` aumenta quando uma nova conferência é iniciada com sucesso.

- **Sala comum:** aumenta quando o primeiro participante entra numa sala vazia.
- **Sala de equipa:** aumenta quando o Leader abre a conferência com sucesso.

A entrada de participantes adicionais numa conferência já iniciada não aumenta este contador.

### 2.4. Conferências falhadas

O KPI `failed_conferences` contabiliza falhas técnicas durante a abertura de conferências.

São consideradas:
- Falhas imediatas no encaminhamento para o SEMS.
- Respostas SIP `408 Request Timeout`.
- Respostas SIP de erro `5xx`.

### 2.5. Pedidos aceites na sala de equipa

O KPI `team_requests_accepted` aumenta quando:

1. Um colaborador pede autorização para entrar na sala.
2. O Leader aceita o pedido através da tecla `#`.
3. O colaborador entra efetivamente na conferência, após a resposta SIP `200 OK`.

A aprovação, por si só, não é suficiente para contabilizar uma entrada bem-sucedida.

### 2.6. Pedidos rejeitados na sala de equipa

O KPI `team_requests_rejected` aumenta quando o Leader rejeita um pedido de entrada pendente com a tecla `*`.

A chamada do colaborador é rejeitada com a resposta SIP `603 Decline`.

## 3. Implementação

A implementação foi realizada nos seguintes ficheiros:

- `src/kamailio/kamailio.cfg`
- `src/kamailio/app.py`

### 3.1. Armazenamento em memória

Foi utilizada a tabela `kpi` do módulo `htable` do Kamailio.

```cfg
modparam("htable", "htable", "kpi=>size=6;initval=0;")
```

Os seis indicadores são inicializados com o valor zero durante o arranque do Kamailio.

Na implementação da US11, os contadores são incrementados através de:

```python
KSR.htable.sht_inc("kpi", "successful_registrations")
```

O nome do KPI é alterado conforme o evento que se pretende contabilizar.

### 3.2. Monitorização das conferências

Foram utilizados os mecanismos de processamento SIP do Kamailio para identificar o início, o funcionamento e as falhas das conferências.

Na sala comum, a tabela `common_calls` permite identificar chamadas através do respetivo `Call-ID` e evitar contabilizações repetidas. O contador `common_active` acompanha os participantes ativos na sala.

Na sala de equipa, o estado `team_open` permite identificar se a conferência já foi aberta pelo Leader.

Também foram utilizados callbacks de resposta e falha para acompanhar os resultados dos pedidos `INVITE`.

## 4. Execução do projeto

### 4.1. Iniciar o Docker

Abrir o Docker Desktop e confirmar que o Docker Engine está a funcionar.

Na raiz do projeto, executar:

```powershell
docker compose up -d
```

Confirmar os serviços:

```powershell
docker compose ps
```

Os principais serviços são:

- `kamailio` — servidor SIP.
- `sems` — servidor de conferências.
- `redis` — serviço auxiliar.
- `terminal_maria`, `terminal_joao`, `terminal_leader` e `terminal_manel` — terminais Twinkle.

### 4.2. Iniciar o XLaunch

No Windows, abrir o XLaunch com as seguintes opções:

1. Multiple windows.
2. Display number: 0.
3. Start no client.
4. Finish.

Manter o XLaunch aberto durante os testes dos terminais Twinkle.

## 5. Consulta dos KPIs

Para consultar todos os KPIs em memória:

```powershell
docker compose exec kamailio kamcmd htable.dump kpi
```

Para consultar individualmente:

```powershell
docker compose exec kamailio kamcmd htable.get kpi successful_registrations
docker compose exec kamailio kamcmd htable.get kpi forbidden_accesses
docker compose exec kamailio kamcmd htable.get kpi total_conferences
docker compose exec kamailio kamcmd htable.get kpi failed_conferences
docker compose exec kamailio kamcmd htable.get kpi team_requests_accepted
docker compose exec kamailio kamcmd htable.get kpi team_requests_rejected
```

Os valores da `htable` são não persistentes, ou seja, são reiniciados quando o Kamailio reinicia.

A persistência dos KPIs é desenvolvida separadamente na **US14**.

## 6. Testes realizados

### 6.1. Registos bem-sucedidos

**Procedimento:**

1. Iniciar o Kamailio.
2. Abrir o Twinkle da Maria.
3. Efetuar um registo SIP.
4. Consultar o KPI `successful_registrations`.

**Resultado:** o registo foi aceite e o contador aumentou.

### 6.2. Acessos proibidos — Manel

**Procedimento:**

1. Abrir o Twinkle do Manel, pertencente ao domínio `outro.operador`.
2. Tentar realizar uma chamada para `sip:maria@acme.operador`.
3. Consultar o KPI `forbidden_accesses`.
4. Verificar os logs do Kamailio.

**Resultado:** o pedido `INVITE` foi rejeitado com `403 Forbidden` e contabilizado.

O comando utilizado para consultar os pedidos bloqueados foi:

```powershell
docker compose logs --since=10m kamailio | Select-String "US6: bloqueado"
```

Nos testes também foram observados pedidos `REGISTER` rejeitados do Manel.

### 6.3. Conferência comum

**Procedimento:**

1. A Maria liga para `sip:common@acme.operador`.
2. Confirmar que a chamada é estabelecida.
3. Consultar `total_conferences`.
4. O João entra na mesma conferência.
5. Confirmar que o contador não aumenta novamente.

**Resultado:** apenas a abertura de uma nova conferência foi contabilizada.

Também foi verificado que o contador `common_active` acompanha a entrada e saída dos participantes.

### 6.4. Conferência de equipa

**Procedimento:**

1. O Leader liga para `sip:team@acme.operador`.
2. Confirmar que a sala abre com sucesso.
3. Consultar `total_conferences`.

**Resultado:** a abertura da conferência de equipa foi contabilizada.

### 6.5. Falha ao iniciar uma conferência

**Procedimento:**

1. Parar o SEMS:

```powershell
docker compose stop sems
```

2. Tentar iniciar uma conferência comum ou de equipa.
3. Consultar o KPI `failed_conferences`.
4. Voltar a iniciar o SEMS:

```powershell
docker compose start sems
```

**Resultado:** a falha no encaminhamento foi detetada e contabilizada.

Também foi testado o cenário de timeout através da pausa do SEMS:

```powershell
docker compose pause sems
```

Neste cenário, foi observada uma falha SIP `408 Request Timeout`, corretamente contabilizada.

Para retomar o servidor:

```powershell
docker compose unpause sems
```

### 6.6. Pedido de entrada aceite

**Procedimento:**

1. O Leader abre a sala `team`.
2. A Maria pede autorização para entrar.
3. O Leader aceita através da tecla `#`.
4. A Maria entra na conferência.
5. Consultar o KPI `team_requests_accepted`.

**Resultado:** o contador aumentou após a entrada efetiva da Maria.

### 6.7. Pedido de entrada rejeitado

**Procedimento:**

1. Manter a conferência de equipa aberta.
2. O João solicita autorização para entrar.
3. O Leader rejeita através da tecla `*`.
4. Consultar o KPI `team_requests_rejected`.

**Resultado:** a chamada foi rejeitada e o contador aumentou.

## 7. Comportamento do terminal Manel

Durante os testes, foi identificado um comportamento do Twinkle que provocava incrementos indesejados no KPI `forbidden_accesses`.

### 7.1. Pedidos REGISTER repetidos

Posteriormente, verificou-se que, após uma tentativa manual de registo do Manel, o Twinkle continuava a enviar pedidos `REGISTER`.

Como o Manel pertence ao domínio `outro.operador`, estes pedidos eram rejeitados pelo Kamailio com `403 Forbidden`, aumentando repetidamente o KPI `forbidden_accesses`.

Os logs apresentaram várias entradas semelhantes a:

```text
US6: bloqueado REGISTER de sip:manel@outro.operador
```

Foi confirmada a configuração:

```ini
register_at_startup=no
```

Tanto no ficheiro original como no ficheiro utilizado pelo contentor Docker.

Após reiniciar o Twinkle do Manel, sem efetuar um novo registo manual, o contador manteve-se estável durante o período de observação.

### 7.2. Procedimento recomendado para os testes

Para testar o bloqueio de utilizadores externos:

1. Iniciar o Twinkle do Manel.
2. Não realizar um registo manual.
3. Tentar ligar diretamente para `sip:maria@acme.operador`.
4. Confirmar que o Kamailio devolve `403 Forbidden`.
5. Verificar o incremento do KPI `forbidden_accesses`.

Este procedimento permite testar a funcionalidade de segurança sem iniciar tentativas repetidas de registo.

**Nota:** cada pedido SIP rejeitado é contabilizado individualmente. Assim, vários `REGISTER` automáticos podem aumentar o contador várias vezes, mesmo que tenham origem numa única tentativa manual.

## 8. Resultados e conclusão

A US11 permitiu implementar e testar os seis indicadores definidos para a monitorização do ConferenceControl 2.0.

Foram validados os seguintes comportamentos:

- Contabilização de registos SIP bem-sucedidos.
- Contabilização de acessos proibidos.
- Identificação da abertura de novas conferências.
- Deteção de falhas técnicas no início de conferências.
- Contabilização de pedidos de entrada aceites.
- Contabilização de pedidos de entrada rejeitados.

Também foi analisado o comportamento do Twinkle do Manel, distinguindo pedidos SIP legítimos para os testes de segurança de mensagens automáticas que poderiam aumentar os contadores.

**Estado:** US11 implementada e validada localmente, com os seis KPIs disponíveis em memória através do módulo `htable` do Kamailio.

A persistência dos indicadores entre reinícios é tratada na US14.