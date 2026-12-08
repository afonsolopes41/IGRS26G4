# ConferenceControl 2.0 — IGRS 2026/27 Grupo 4
# Lógica do serviço em Python (KEMI). Baseado no script do Laboratório 5.
# Cada user story acrescenta código na rota do seu método SIP.

import os
import re
import KSR as KSR
from aux_classes import RedisDB   # do Lab 5: persistência em Redis (US14)

# --- Constantes (confirmar com o professor) ---
DOMAIN = os.getenv("SIP_DOMAIN") or "acme.operador"
LEADER_AOR = "sip:leader@acme.operador"      # AoR do team leader
CONF_HOST = "sems:5050"                      # servidor de conferências SEMS (Lab 5)


def mod_init():
    KSR.info("===== ConferenceControl 2.0: mod_init\n")
    return kamailio()


class kamailio:
    def __init__(self):
        KSR.info("===== ConferenceControl 2.0: init (domínio %s)\n" % DOMAIN)
        self.db = RedisDB("sipnet.redis")

    def child_init(self, rank):
        return 0

    # --- Rota principal: despacha por método SIP ---
    def ksr_request_route(self, msg):
        if KSR.maxfwd.process_maxfwd(10) < 0:
            reply(483, "Too Many Hops")
            return 1

        # --- US6: Bloquear utilizadores/domínios externos ---
        if msg.Method != "ACK" and not is_acme(pv("$fd")):
            KSR.info("US6: bloqueado %s de %s\n" % (msg.Method, pv("$fu")))

            # US11: Contabilizar acessos proibidos
            KSR.htable.sht_inc("kpi", "forbidden_accesses")

            reply(403, "Forbidden")
            return 1

        # Pedidos dentro de um diálogo (BYE, ACK, re-INVITE)
        if KSR.siputils.has_totag() > 0:
            return self.route_in_dialog(msg)

        if msg.Method == "CANCEL":
            if KSR.tm.t_check_trans() > 0:
                KSR.tm.t_relay()
            return 1
        if msg.Method == "REGISTER":
            return self.route_register(msg)
        if msg.Method == "INVITE":
            return self.route_invite(msg)
        if msg.Method == "MESSAGE":
            return self.route_message(msg)

        reply(405, "Method Not Allowed")
        return 1

    # --- Pedidos dentro de um diálogo ---
    def route_in_dialog(self, msg):
        # US7: Se for BYE enviado pelo leader, fecha a sala de equipa
        if msg.Method == "BYE" and pv("$fu") == LEADER_AOR and pv("$tU") == "team":
            KSR.pv.sets("$sht(room=>team_open)", "0")
            KSR.pv.sets("$sht(room=>team_owner)", "")
            KSR.info("US7: sala de equipa FECHADA, room apagada\n")

        # US11: Identificar o fim das chamadas
        if msg.Method == "BYE":
            KSR.info("US11: BYE recebido - Call-ID: %s\n" % pv("$ci"))

        if KSR.rr.loose_route() > 0: # Cenário de Encerramento

            # US11: Atualizar participantes quando uma chamada termina
            if msg.Method == "BYE":
                call_id = pv("$ci")

                if call_id and KSR.htable.sht_get("common_calls", call_id) is not None:
                    KSR.htable.sht_rm("common_calls", call_id)
                    KSR.htable.sht_dec("room", "common_active")

            KSR.tm.t_relay()
            return 1

        if msg.Method == "ACK":
            if KSR.tm.t_check_trans() > 0:
                KSR.tm.t_relay()
            return 1
        reply(404, "Not Here")
        return 1

   # --- REGISTER: US1 (Rafael Reis) e US2 (Afonso) ---
    def route_register(self, msg):
        # US1: Rejeitar domínios que não sejam acme.operador
        domain = pv("$rd")
        if not is_acme(domain):

            # US11: Contabilizar acessos proibidos
            KSR.htable.sht_inc("kpi", "forbidden_accesses")

            reply(403, "Forbidden")
            return 1

        # US2: registo e deregisto de utilizadores acme.operador
        # Deregisto (Expires 0) de quem não está registado -> 404 Not Found
        if is_deregister() and KSR.registrar.registered_uri("location", pv("$tu")) < 0:
            KSR.info("US2: deregisto de %s sem registo -> 404\n" % pv("$tu"))
            reply(404, "Not Found")
            return 1

        # Registo, refresh ou deregisto válido: o registrar atualiza a base de
        # dados de registos (usrloc) e responde 200 OK
        resultado = KSR.registrar.save("location", 0)

        # US11: Contabilizar registos bem-sucedidos
        if resultado > 0 and not is_deregister():
            KSR.htable.sht_inc("kpi", "successful_registrations")

        return 1

    # --- INVITE: US3, US5, US6, US7, US8, US9 ---
    def route_invite(self, msg):
        # US6 (serviço seguro): quem inicia a chamada tem de estar registado
        if not caller_registered():
            KSR.info("US6: INVITE de %s sem registo -> 403\n" % pv("$fu"))

            # US11: Contabilizar acessos proibidos
            KSR.htable.sht_inc("kpi", "forbidden_accesses")

            reply(403, "Forbidden")
            return 1

        # US5: Sala de conferencias comum (Goncalo)
        if pv("$rU") == "common" and is_acme(pv("$rd")):

            # US11: Monitorizar entradas na conferencia
            KSR.tm.t_on_reply("ksr_onreply_route_common")

            # US11: Monitorizar falhas SIP ao iniciar uma conferencia
            if KSR.htable.sht_get("room", "common_active") == 0:
                KSR.tm.t_on_failure("ksr_failure_route_INVITE")

            resultado = forward_to_conference("common")

            # US11: Contabilizar falhas ao iniciar conferencias
            if resultado < 0 and KSR.htable.sht_get("room", "common_active") == 0:
                KSR.htable.sht_inc("kpi", "failed_conferences")
                KSR.info("US11: Falha ao iniciar conferencia common\n")

            return 1

        
        # US7 & US8: Sala de equipa (team@acme.operador)
        if pv("$rU") == "team" and is_acme(pv("$rd")):
            team_open = KSR.pv.get("$sht(room=>team_open)")

            # US8: Se a sala estiver fechada (não for "1") e quem liga NÃO for o leader
            if team_open != "1" and pv("$fu") != LEADER_AOR:
                KSR.info("US8: Sala de equipa fechada. A rejeitar INVITE de %s com 480.\n" % pv("$fu"))
                reply(480, "Temporarily Unavailable")
                return 1

            # US7: Se for o leader a abrir a sala, armamos o reply route para apanhar o 200 OK
            if pv("$fu") == LEADER_AOR:
                KSR.tm.t_on_reply("ksr_reply_route")
            
            forward_to_conference("team")
            return 1
        
        if KSR.registrar.lookup("location") < 0: # Cenário do Utilizador Não Registado
            reply(404, "Not Found")
            return 1
        KSR.rr.record_route() # Cenário de Chamada Bem-Sucedida
        KSR.tm.t_relay()
        return 1

    # --- MESSAGE: US4 (PIN) e US10 (# / * do leader) ---
    def route_message(self, msg):
        # US6 (serviço seguro): quem envia a mensagem tem de estar registado
        if not caller_registered():
            KSR.info("US6: MESSAGE de %s sem registo -> 403\n" % pv("$fu"))

            # US11: Contabilizar acessos proibidos
            KSR.htable.sht_inc("kpi", "forbidden_accesses")

            reply(403, "Forbidden")
            return 1

        # US4: validar@
        if(pv("$rU") == "validar" and is_acme(pv("$rd"))):
            if (pv("$rb").strip() != "0000" or not is_acme(pv("$fd"))):

                # US11: Contabilizar acessos proibidos
                KSR.htable.sht_inc("kpi", "forbidden_accesses")

                reply(403, "Forbidden")
                return 1
            else:
                KSR.pv.sets("$sht(valid=>$fu)", "1")
                reply(200, "OK")
                return 1
        # US10: resposta do leader
        if KSR.registrar.lookup("location") < 0:
            reply(404, "Not Found")
            return 1
        KSR.tm.t_relay()
        return 1

    def ksr_reply_route(self, msg):
        # US7: 200 OK do INVITE do leader para a team -> sala ABERTA
        # ($rs é um inteiro; só conta o INVITE do leader para team@, não as chamadas normais dele)
        if KSR.pv.geti("$rs") == 200 and pv("$rm") == "INVITE" and pv("$fu") == LEADER_AOR and pv("$tU") == "team":
            KSR.pv.sets("$sht(room=>team_open)", "1")
            KSR.pv.sets("$sht(room=>team_owner)", pv("$fu"))
            KSR.info("US7: sala de equipa ABERTA, owner %s\n" % pv("$fu"))
        return 1

    def ksr_onsend_route(self, msg):
        return 1

    # US11: Contabilizar novas conferencias na sala comum
    def ksr_onreply_route_common(self, msg):
        if str(pv("$rs")) == "200":
            call_id = pv("$ci")

            # US11: Evitar contabilizar a mesma chamada duas vezes
            if call_id and KSR.htable.sht_get("common_calls", call_id) is None:
                KSR.htable.sht_seti("common_calls", call_id, 1)

                # US11: Contabilizar conferencia quando entra o primeiro participante
                if KSR.htable.sht_inc("room", "common_active") == 1:
                    KSR.htable.sht_inc("kpi", "total_conferences")

        return 1


    def ksr_failure_route_INVITE(self, msg):
        # US11: Obter o codigo da falha SIP
        code = int(pv("$T_reply_code") or 0)

        # US11: Contabilizar falhas tecnicas
        if code == 408 or 500 <= code <= 599:
            KSR.htable.sht_inc("kpi", "failed_conferences")
            KSR.info("US11: Falha SIP %d ao iniciar conferencia\n" % code)

        return 1


    def ksr_htable_event(self, msg, evname):
        if evname == "htable:mod-init":
            KSR.htable.sht_seti("kpi", "successful_registrations", 0)
            KSR.htable.sht_seti("kpi", "forbidden_accesses", 0)
            KSR.htable.sht_seti("kpi", "team_requests_accepted", 0)
            KSR.htable.sht_seti("kpi", "team_requests_rejected", 0)
            KSR.htable.sht_seti("kpi", "total_conferences", 0)
            KSR.htable.sht_seti("kpi", "failed_conferences", 0)
            KSR.htable.sht_seti("room", "common_active", 0)
        return 1


# --- Helpers partilhados pelo grupo ---

def pv(name):
    """Lê uma pseudo-variável do Kamailio (ex.: pv("$fd")); devolve "" se não existir."""
    value = KSR.pv.get(name)
    return value if value is not None else ""


def caller_registered():
    """US6: True se quem inicia o pedido (From) estiver registado."""
    if pv("$si") == pv("$Ri"):
        return True
    return KSR.registrar.registered_uri("location", pv("$fu")) > 0


def is_acme(domain):
    """True se o domínio for o do operador ACME. (sem distinguir maiúsculas)"""
    return domain.lower() == DOMAIN


def is_deregister():
    """True se o REGISTER for um deregisto: Expires: 0, Contact: * ou ;expires=0 no Contact."""
    expires = pv("$hdr(Expires)").strip()
    contact = pv("$hdr(Contact)").replace(" ", "").lower()
    return expires == "0" or contact == "*" or re.search(r"expires=0(?!\d)", contact) is not None


def reply(code, reason):
    """Responde sem estado (stateless) ao pedido atual."""
    KSR.sl.send_reply(code, reason)


def forward_to_conference(room):
    """Encaminha o pedido atual para a sala `room` do SEMS (ex.: "common", "team")."""
    KSR.pv.sets("$ru", "sip:%s@%s" % (room, CONF_HOST))
    KSR.rr.record_route()
    return KSR.tm.t_relay()
