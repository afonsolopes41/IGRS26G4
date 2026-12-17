# Especificação YANG dos KPIs (US12)

O módulo YANG [`conferencecontrol_kpis.yang`](../../src/gnmi/conferencecontrol_kpis.yang) define os containers kpi do ConferenceControl 2.0. O módulo usa o tipo standard `yang:counter64` (`ietf-yang-types`) e todos os KPIs são `config false`, ou seja, só de leitura.

| Node YANG | Chave Kamailio (`htable kpi`) | Significado |
| --- | --- | --- |
| `/kpis/successful-registrations` | `successful_registrations` | Registos concluídos com sucesso |
| `/kpis/forbidden-accesses` | `forbidden_accesses` | Pedidos recusados por acesso não autorizado |
| `/kpis/team-requests-accepted` | `team_requests_accepted` | Pedidos de acesso à sala de equipa aceites |
| `/kpis/team-requests-rejected` | `team_requests_rejected` | Pedidos de acesso à sala de equipa rejeitados |
| `/kpis/total-conferences` | `total_conferences` | Conferências iniciadas com sucesso |
| `/kpis/failed-conferences` | `failed_conferences` | Falhas ao iniciar conferências |

As seis chaves são inicializadas pela configuração do serviço. Os contadores de pedidos da sala de equipa estão definidos no modelo e inicializados, mas ainda não são incrementados pela lógica SIP.
