# US14 — Persistência e armazenamento em memória dos KPIs

**Responsável:** Gonçalo Batista
**Projeto:** ConferenceControl 2.0 — IGRS 2026/27, Grupo 4
**Sprint:** 3
**Épico:** E4 — Monitorização
**Estimativa:** 3 SP

> **User Story:** Como operador, quero guardar os KPIs de forma persistente e não persistente, para não perder métricas e consultá-las rapidamente.

## 1. Objetivo

A US14 complementa a US11, responsável pela contabilização dos indicadores de desempenho (KPIs) em memória, através da implementação de armazenamento persistente no **Redis**.

Cada evento SIP relevante atualiza simultaneamente dois contadores:

- **Não persistente:** armazenado na `htable` do Kamailio.
- **Persistente:** armazenado no Redis.

A integração com a US13 permite consultar ambos os tipos de KPIs através do protocolo **gNMI**.

O principal objetivo é garantir que os valores persistentes são conservados após o reinício do Kamailio e do próprio Redis, enquanto os contadores em memória são reinicializados.

## 2. KPIs armazenados

Foram considerados seis indicadores de desempenho:

| KPI | Descrição |
|---|---|
| `successful_registrations` | Número de registos SIP concluídos com sucesso. |
| `forbidden_accesses` | Número de pedidos recusados por acesso não autorizado. |
| `team_requests_accepted` | Número de pedidos de entrada na sala de equipa aceites. |
| `team_requests_rejected` | Número de pedidos de entrada na sala de equipa rejeitados. |
| `total_conferences` | Número total de conferências iniciadas com sucesso. |
| `failed_conferences` | Número de falhas ao iniciar conferências. |

Os contadores persistentes representam valores acumulados desde o início da recolha e não são reinicializados com o Kamailio.

## 3. Implementação

### 3.1. Atualização dos KPIs

A atualização dos contadores é centralizada na função `increment_kpi()` do ficheiro `src/kamailio/app.py`:

```python
def increment_kpi(self, name):
    KSR.htable.sht_inc("kpi", name)

    try:
        self.db.incr("kpi:" + name)
    except Exception as e:
        KSR.err("US14: Erro ao guardar KPI no Redis: %s\n" % e)
```

Esta função realiza duas operações:

1. Incrementa o KPI na `htable` do Kamailio, utilizando `KSR.htable.sht_inc()`.
2. Incrementa o mesmo KPI no Redis, utilizando `self.db.incr()`.

A ligação ao Redis é estabelecida através da classe `RedisDB`:

```python
self.db = RedisDB("sipnet.redis")
```

Os seis contadores não persistentes são inicializados com o valor `0` no evento `htable:mod-init`.

No Redis, os valores são armazenados através de chaves com o prefixo `kpi:`, por exemplo:

```text
kpi:successful_registrations
kpi:forbidden_accesses
kpi:team_requests_accepted
kpi:team_requests_rejected
kpi:total_conferences
kpi:failed_conferences
```

### 3.2. Persistência no Redis

O serviço Redis é executado num contentor Docker, utilizando a imagem `redis:7-alpine`.

A persistência é assegurada através da utilização de um volume Docker e do mecanismo **Append Only File (AOF)**.

Desta forma, os contadores permanecem armazenados mesmo quando o processo Redis é reiniciado.

### 3.3. Integração com gNMI

A integração com a US13 permite consultar os dois tipos de armazenamento através de uma única interface gNMI.

Foram definidos dois caminhos:

| Caminho gNMI | Origem | Tipo |
|---|---|---|
| `/kpis` | `htable` do Kamailio | Não persistente |
| `/persistent-kpis` | Redis | Persistente |

O servidor gNMI utiliza:

- `kamcmd` para consultar os KPIs não persistentes.
- A biblioteca Python `redis` para consultar os KPIs persistentes.

O modelo `conferencecontrol_kpis.yang` define ambos os contentores, com seis folhas (`leaf`) do tipo `yang:counter64` em cada um.

Assim, é possível consultar os 12 valores através de um único pedido gNMI `Get()`.

## 4. Diagramas

### 4.1. Diagrama de sequência

```mermaid
sequenceDiagram
    participant U as Utilizador (Twinkle)
    participant K as Kamailio
    participant H as htable (US11)
    participant R as Redis (US14)
    participant G as Servidor gNMI (US13)
    participant O as Operador

    U->>K: Evento SIP relevante
    K->>H: Incrementar KPI em memória
    K->>R: INCR kpi:nome

    O->>G: Get /kpis
    G->>H: Consultar htable
    H-->>G: Valores não persistentes

    O->>G: Get /persistent-kpis
    G->>R: Consultar Redis
    R-->>G: Valores persistentes

    G-->>O: GetResponse
```

### 4.2. Diagrama de estados

```mermaid
stateDiagram-v2
    [*] --> Inicial

    Inicial: htable = 0
    Inicial: Redis = N

    Incrementado: htable = 1
    Incrementado: Redis = N+1

    ReinicioKamailio: htable = 0
    ReinicioKamailio: Redis = N+1

    ReinicioRedis: htable = 0
    ReinicioRedis: Redis = N+1

    Inicial --> Incrementado: Evento SIP
    Incrementado --> ReinicioKamailio: Reiniciar Kamailio
    ReinicioKamailio --> ReinicioRedis: Reiniciar Redis
```

O valor `N` representa o valor histórico armazenado no Redis antes de um novo evento.

## 5. Testes realizados

Os testes foram executados com Docker Compose, Kamailio, Redis, SEMS e terminais Twinkle, na branch `feature/US14-persistencia-kpis`.

### 5.1. Teste de incremento dos KPIs

Foi realizada uma chamada para a sala de equipa `sip:team@acme.operador`.

Após a abertura da sala pelo Leader, um colaborador tentou entrar na conferência. O Leader rejeitou o pedido através da tecla `*`, enviada por DTMF/SIP INFO.

Esta operação provocou o incremento do KPI `team_requests_rejected` em ambos os sistemas de armazenamento.

Numa das validações realizadas, foram obtidos os seguintes resultados:

| Momento | htable | Redis |
|---|---:|---:|
| Antes da rejeição | 0 | 4 |
| Após a rejeição | 1 | 5 |
| Após reiniciar Kamailio | 0 | 5 |

Verificou-se que ambos os contadores foram incrementados corretamente, mas apenas o contador persistente conservou o valor após o reinício.

### 5.2. Teste de consulta dos KPIs através de gNMI

Foi realizada uma consulta simultânea aos seis KPIs não persistentes e aos seis KPIs persistentes.

**Comando utilizado no PowerShell:**

```powershell
docker exec kamailio python3 -c "import grpc; from gnmi import gnmi_pb2 as pb, gnmi_pb2_grpc as rpc; c=grpc.insecure_channel('127.0.0.1:57400'); req=pb.GetRequest(path=[pb.Path(elem=[pb.PathElem(name=n)]) for n in ('kpis','persistent-kpis')]); res=rpc.gNMIStub(c).Get(req,timeout=5); print('\n'.join('/'+'/'.join(e.name for e in u.path.elem)+' = '+str(u.val.uint_val) for n in res.notification for u in n.update))"
```

Foram obtidos os seguintes resultados:

| KPI | Não persistente — Antes | Não persistente — Após eventos | Não persistente — Após reinício | Persistente — Antes | Persistente — Após eventos | Persistente — Após reinício |
|---|---:|---:|---:|---:|---:|---:|
| Registos bem-sucedidos | 0 | 4 | 0 | 33 | 37 | 37 |
| Acessos proibidos | 0 | 0 | 0 | 108 | 108 | 108 |
| Pedidos aceites | 0 | 1 | 0 | 3 | 4 | 4 |
| Pedidos rejeitados | 0 | 1 | 0 | 6 | 7 | 7 |
| Conferências iniciadas | 0 | 2 | 0 | 8 | 10 | 10 |
| Conferências falhadas | 0 | 0 | 0 | 2 | 2 | 2 |

Os resultados demonstram que o gNMI consegue consultar os 12 KPIs e distinguir os valores provenientes dos dois sistemas de armazenamento.

Após o reinício do Kamailio, os seis KPIs não persistentes regressaram a zero, enquanto os seis KPIs persistentes conservaram os valores acumulados.

### 5.3. Teste de persistência após reiniciar o Redis

Foi também realizado um teste de reinício do próprio Redis.

**Comandos utilizados:**

```powershell
docker exec sipnet.redis redis-cli GET kpi:team_requests_rejected
docker compose restart redis
docker exec sipnet.redis redis-cli GET kpi:team_requests_rejected
```

Resultados obtidos:

| Momento | Valor |
|---|---:|
| Antes de reiniciar o Redis | 5 |
| Após reiniciar o Redis | 5 |

Este teste foi realizado antes dos testes posteriores que elevaram o valor persistente de rejeições para `7`.

O resultado confirmou que os contadores persistentes não são perdidos após o reinício do serviço Redis.

### 5.4. Evidências dos testes

As capturas de ecrã encontram-se na pasta `tests/US11-US14/`.

**US11 — Consulta dos KPIs não persistentes através do gNMI**

![US11 - gNMI](../../../tests/US11-US14/US11-gNMI.png)

**US11 e US14 — Comparação dos KPIs**

![US11 e US14](../../../tests/US11-US14/US11-US14.png)

**US11, US13 e US14 — Consulta conjunta dos KPIs persistentes e não persistentes através do gNMI**

![US11 e US14 - gNMI](../../../tests/US11-US14/US11-US14-gNMI.png)

### 5.5. Resultados dos testes

| Teste | Resultado |
|---|---|
| Incremento dos KPIs na htable | Sucesso |
| Incremento dos KPIs no Redis | Sucesso |
| Consulta dos KPIs não persistentes pelo gNMI | Sucesso |
| Consulta dos KPIs persistentes pelo gNMI | Sucesso |
| Consulta conjunta dos 12 KPIs | Sucesso |
| Reinicialização dos KPIs não persistentes após reinício do Kamailio | Sucesso |
| Conservação dos KPIs persistentes após reinício do Kamailio | Sucesso |
| Conservação dos KPIs persistentes após reinício do Redis | Sucesso |

## 6. Ficheiros relevantes

| Ficheiro | Finalidade |
|---|---|
| `src/kamailio/app.py` | Atualização simultânea dos KPIs na htable e no Redis. |
| `src/kamailio/aux_classes.py` | Classe auxiliar de acesso ao Redis. |
| `docker-compose.yaml` | Configuração do Redis e do armazenamento persistente. |
| `src/gnmi/gnmi_server.py` | Consulta dos KPIs através de gNMI. |
| `src/gnmi/conferencecontrol_kpis.yang` | Modelo YANG dos KPIs persistentes e não persistentes. |
| `tests/US11-US14/` | Evidências dos testes realizados. |

## 7. Conclusão

A US14 permitiu implementar o armazenamento persistente dos seis KPIs do serviço ConferenceControl 2.0, complementando o armazenamento não persistente da US11.

A utilização simultânea da `htable` e do Redis permite consultar rapidamente as métricas atuais e conservar os valores acumulados entre reinícios dos serviços.

Os testes demonstraram que os KPIs são atualizados corretamente após eventos SIP reais, que os contadores em memória são reinicializados após o reinício do Kamailio e que os contadores persistentes mantêm os valores após o reinício do Kamailio e do Redis.

Por fim, a integração com a US13 permitiu disponibilizar os dois conjuntos de métricas através de gNMI, possibilitando a consulta conjunta dos 12 KPIs numa única operação.