# ConferenceControl 2.0 — IGRS 2026/27 Grupo 4
# Lógica do serviço em Python (KEMI). Baseado no script do Laboratório 5.
# Cada user story acrescenta código na rota do seu método SIP.

import os
import re
import threading
import time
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

    # --- US13: servidor gNMI numa thread, num processo do Kamailio dedicado ---
    # O rtimer do kamailio.cfg chama esta função para arrancar o gnmi separadamente
    def ksr_gnmi_timer(self, msg, evname=None):
        from gnmi_server import gnmi_server
        
        threading.Thread(target=gnmi_server, name="gnmi-server", daemon=True).start()
        KSR.info("US13: thread do servidor gNMI lançada (porta 57400)\n")
        while True:
            time.sleep(3600)
            
    # --- Rota principal: despacha por método SIP ---
    def ksr_request_route(self, msg):
        if KSR.maxfwd.process_maxfwd(10) < 0:
            reply(483, "Too Many Hops")
            return 1

        # --- US6: Bloquear utilizadores/domínios externos ---
        if msg.Method != "ACK" and not is_acme(pv("$fd")):
            KSR.info("US6: bloqueado %s de %s\n" % (msg.Method, pv("$fu")))

            # US11: Contabilizar acessos proibidos
            self.increment_kpi("forbidden_accesses")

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
        # US10/US15: tecla do responsável da sala, enviada como DTMF por SIP INFO
        if msg.Method == "INFO" and pv("$tU") == "team" and pv("$fu") == room_owner():
            return self.route_owner_dtmf(msg)
        # US7 + US15: alguém sai da sala de equipa. Se for o responsável, a sala passa
        # para o substituto que ele indicou ou fecha, com BYE a todos (substitui o fecho da US7)
        if msg.Method == "BYE" and pv("$tU") == "team":
            self.on_team_leave(pv("$fu"))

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
            self.increment_kpi("forbidden_accesses")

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

        # US11/US14: Contabilizar registos bem-sucedidos
        if resultado > 0 and not is_deregister():
            self.increment_kpi("successful_registrations")

        return 1

    # --- INVITE: US3, US5, US6, US7, US8, US9 ---
    def route_invite(self, msg):
        # US6 (serviço seguro): quem inicia a chamada tem de estar registado
        if not caller_registered():
            KSR.info("US6: INVITE de %s sem registo -> 403\n" % pv("$fu"))

            # US11: Contabilizar acessos proibidos
            self.increment_kpi("forbidden_accesses")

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
                self.increment_kpi("failed_conferences")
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

                # US11: Monitorizar falhas SIP ao iniciar a conferencia
                if team_open != "1":
                    KSR.tm.t_on_failure("ksr_failure_route_INVITE")

                resultado = forward_to_team_room()

                # US11: Contabilizar falhas imediatas de encaminhamento
                if resultado < 0 and team_open != "1":
                    self.increment_kpi("failed_conferences")
                    KSR.info("US11: Falha ao iniciar conferencia team\n")

                return 1

            # US9: sala aberta e pedido de um colaborador -> aprovação do responsável
            return self.request_owner_approval(msg)

        if KSR.registrar.lookup("location") < 0: # Cenário do Utilizador Não Registado
            reply(404, "Not Found")
            return 1
        KSR.rr.record_route() # Cenário de Chamada Bem-Sucedida
        KSR.tm.t_relay()
        return 1

    # --- MESSAGE: US4 (PIN) ---
    def route_message(self, msg):
        # US6 (serviço seguro): quem envia a mensagem tem de estar registado
        if not caller_registered():
            KSR.info("US6: MESSAGE de %s sem registo -> 403\n" % pv("$fu"))

            # US11: Contabilizar acessos proibidos
            self.increment_kpi("forbidden_accesses")

            reply(403, "Forbidden")
            return 1

        # US4: validar@
        if(pv("$rU") == "validar" and is_acme(pv("$rd"))):
            if (pv("$rb").strip() != "0000" or not is_acme(pv("$fd"))):

                # US11: Contabilizar acessos proibidos
                self.increment_kpi("forbidden_accesses")

                reply(403, "Forbidden")
                return 1
            else:
                KSR.pv.sets("$sht(valid=>$fu)", "1")
                reply(200, "OK")
                return 1
        if KSR.registrar.lookup("location") < 0:
            reply(404, "Not Found")
            return 1
        KSR.tm.t_relay()
        return 1

    # ==================================================================
    # Sala de equipa: US9/US10/US15 (Afonso Lopes)
    # Estado partilhado (htable "room", chaves da US7):
    #   room=>team_open   "1" sala aberta, "0" fechada
    #   room=>team_owner  AoR de quem aprova pedidos (leader, ou o substituto da US15)
    #   room=>members     AoRs na sala, por ordem de entrada (US15)
    #   room=>dlg::<AoR>  "callid|ftag|ttag" do diálogo de cada participante (US15)
    #   room=>delegate    AoR indicado pelo responsável para ficar com a sala (US15)
    # Pedidos pendentes (htable "pending"): pending=><AoR> = "index:label",
    #   pending=>queue = AoRs por ordem de chegada (US9/US10)
    # ==================================================================
    # ---------------- US9: pedir aprovação ----------------
    def request_owner_approval(self, msg):
        """US9: suspende o INVITE e envia uma MESSAGE ao responsável da sala."""
        requester = pv("$fu")
        owner = room_owner()
        if KSR.registrar.registered_uri("location", owner) < 0:
            reply(480, "Temporarily Unavailable")      # responsável não contactável
            return 1

        KSR.tm.t_newtran()                     # transação: absorve retransmissões do INVITE
        KSR.tm.t_reply(100, "Trying")          # o terminal deixa de retransmitir
        if KSR.tmx.t_suspend() < 0:
            KSR.tm.t_reply(500, "Server Internal Error")
            return 1

        index = KSR.pv.geti("$T(id_index)")
        label = KSR.pv.geti("$T(id_label)")
        KSR.htable.sht_sets("pending", requester, "%d:%d" % (index, label))
        list_add("pending", "queue", requester)
        KSR.info("US9: INVITE de %s suspenso (index=%d label=%d)\n" % (requester, index, label))

        send_message(owner, "sip:team@" + DOMAIN,
                     "%s pede para entrar na sala de equipa. Tecla # aceita, tecla * rejeita." % requester)
        return 1

    # ---------------- US10: decisão do responsável ----------------
    def route_owner_dtmf(self, msg):
        """US10/US15: o responsável carrega uma tecla durante a conferência. O Twinkle
        envia-a num SIP INFO (application/dtmf-relay: "Signal=#"), que passa pelo
        Kamailio graças ao Record-Route. O INFO é respondido aqui (não vai ao SEMS).
          #  aceita o primeiro pedido pendente (US10)
          *  rejeita o primeiro pedido pendente (US10)
          0  recebe por MESSAGE a lista numerada de quem está na sala (US15)
          1-9 indica esse participante como substituto quando sair (US15)"""
        key = dtmf_key(pv("$rb"))
        reply(200, "OK")
        if key in ("#", "*"):
            self.decide(key, list_first("pending", "queue"))
        elif key == "0":
            self.send_member_list()
        elif key.isdigit():
            self.choose_delegate(int(key))
        return 1

    def decide(self, decision, requester):
        """US10: retoma o INVITE suspenso de `requester` com a decisão # ou *."""
        data = KSR.htable.sht_get("pending", requester) if requester else None
        if not data:
            KSR.info("US10: %s sem pedido pendente\n" % decision)
            return False
        KSR.htable.sht_rm("pending", requester)
        list_remove("pending", "queue", requester)
        index, label = (int(x) for x in data.split(":"))
        KSR.htable.sht_sets("pending", "decision::%d:%d" % (index, label), decision)
        KSR.info("US10: responsavel respondeu %s a %s\n" % (decision, requester))
        if KSR.tmx.t_continue(index, label, "resume_team_invite") < 0:
            KSR.err("US10: o pedido de %s ja tinha expirado\n" % requester)
        return True

    def resume_team_invite(self, msg):
        """US10: corre quando o INVITE suspenso é retomado (t_continue)."""
        key = "decision::%d:%d" % (KSR.pv.geti("$T(id_index)"), KSR.pv.geti("$T(id_label)"))
        decision = KSR.htable.sht_get("pending", key)
        KSR.htable.sht_rm("pending", key)
        if decision == "#":
            # US11: Monitorizar a entrada do participante
            KSR.tm.t_on_reply("ksr_onreply_route_team_member")   # KPI (US11)
            forward_to_team_room()                     # aceite -> SEMS
        elif decision == "close":
            KSR.tm.t_reply(480, "Temporarily Unavailable")   # US15: a sala fechou entretanto
        else:
            self.increment_kpi("team_requests_rejected")   # KPI (US11)
            KSR.tm.t_reply(603, "Decline")             # rejeitado -> serviço recusado
        return 1

    # ---------------- US15: substituto e saída da sala ----------------
    def send_member_list(self):
        """US15 (tecla 0): o servidor envia ao responsável a lista numerada da sala."""
        owner = room_owner()
        others = members_except(owner)
        if others:
            text = "Na sala: " + ", ".join("%d %s" % (i + 1, a) for i, a in enumerate(others))
            text += ". Carregue o numero de quem fica com a sala quando sair."
        else:
            text = "Nao ha mais ninguem na sala."
        send_message(owner, "sip:team@" + DOMAIN, text)

    def choose_delegate(self, n):
        """US15 (tecla 1-9): o responsável indica quem fica com a sala quando sair."""
        owner = room_owner()
        others = members_except(owner)
        if not 1 <= n <= len(others):
            send_message(owner, "sip:team@" + DOMAIN, "Numero %d invalido (tecla 0 para ver a lista)." % n)
            return
        delegate = others[n - 1]
        KSR.htable.sht_sets("room", "delegate", delegate)
        KSR.info("US15: %s indicou %s para ficar com a sala\n" % (owner, delegate))
        send_message(owner, "sip:team@" + DOMAIN, "%s fica com a sala quando sair." % delegate)
        send_message(delegate, "sip:team@" + DOMAIN,
                     "Vai ficar responsavel pela sala de equipa quando %s sair." % owner)

    def on_team_leave(self, aor):
        """US15: quem sai deixa a sala. Se for o responsável, a sala passa para quem
        ele indicou; se não indicou ninguém, o servidor fecha a sala e envia BYE a todos."""
        list_remove("room", "members", aor)
        KSR.htable.sht_rm("room", "dlg::" + aor)
        if aor == KSR.htable.sht_get("room", "delegate"):
            KSR.htable.sht_rm("room", "delegate")         # o substituto saiu antes
        if aor != room_owner():
            return

        delegate = KSR.htable.sht_get("room", "delegate")
        if delegate and delegate in list_get("room", "members"):
            KSR.htable.sht_sets("room", "team_owner", delegate)
            KSR.htable.sht_rm("room", "delegate")
            KSR.info("US15: %s saiu, %s fica responsavel pela sala\n" % (aor, delegate))
            send_message(delegate, "sip:team@" + DOMAIN,
                         "%s saiu. Agora e o responsavel da sala de equipa (# aceita, * rejeita)." % aor)
            return

        KSR.info("US15: %s saiu sem indicar substituto, a sala fecha\n" % aor)
        close_team_room()

    def ksr_reply_route(self, msg):

        # US15: guarda o diálogo de cada participante da sala de equipa (para o BYE a todos)
        if KSR.pv.geti("$rs") == 200 and pv("$rm") == "INVITE" and pv("$tU") == "team":
            aor = pv("$fu")
            KSR.htable.sht_sets("room", "dlg::" + aor, "%s|%s|%s" % (pv("$ci"), pv("$ft"), pv("$tt")))
            list_add("room", "members", aor)

        # US7: 200 OK do INVITE do leader para a team -> sala ABERTA
        # ($rs é um inteiro; só conta o INVITE do leader para team@, não as chamadas normais dele)
        if KSR.pv.geti("$rs") == 200 and pv("$rm") == "INVITE" and pv("$fu") == LEADER_AOR and pv("$tU") == "team":

            # US11: Contabilizar nova conferencia de equipa
            if KSR.htable.sht_get("room", "team_open") != "1":
                self.increment_kpi("total_conferences")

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
                    self.increment_kpi("total_conferences")

        return 1

    # US11: Contabilizar pedidos aceites com entrada na sala
    def ksr_onreply_route_team_member(self, msg):

        if KSR.pv.geti("$rs") == 200:
            self.increment_kpi("team_requests_accepted")
            KSR.info("US11: Participante aceite na sala team\n")

        return 1


    def ksr_failure_route_INVITE(self, msg):
        # US11: Obter o codigo da falha SIP
        code = int(pv("$T_reply_code") or 0)

        # US11: Contabilizar falhas tecnicas
        if code == 408 or 500 <= code <= 599:
            self.increment_kpi("failed_conferences")
            KSR.info("US11: Falha SIP %d ao iniciar conferencia\n" % code)

        return 1

    # US14: Atualizar KPI em memoria e no Redis
    def increment_kpi(self, name):
        KSR.htable.sht_inc("kpi", name)

        try:
            self.db.incr("kpi:" + name)
        except Exception as e:
            KSR.err("US14: Erro ao guardar KPI no Redis: %s\n" % e)

    def ksr_htable_event(self, msg, evname):
        if evname == "htable:mod-init":
            KSR.htable.sht_seti("kpi", "successful_registrations", 0)
            KSR.htable.sht_seti("kpi", "forbidden_accesses", 0)
            KSR.htable.sht_seti("kpi", "team_requests_accepted", 0)
            KSR.htable.sht_seti("kpi", "team_requests_rejected", 0)
            KSR.htable.sht_seti("kpi", "total_conferences", 0)
            KSR.htable.sht_seti("kpi", "failed_conferences", 0)
            KSR.htable.sht_seti("room", "common_active", 0)
            KSR.htable.sht_sets("room", "team_open", "0")
            KSR.htable.sht_sets("room", "team_owner", "")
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


def room_is_open():
    """US7/US8: True se o leader já abriu a sala de equipa."""
    return KSR.htable.sht_get("room", "team_open") == "1"


def room_owner():
    """US10/US15: quem aprova os pedidos (leader, ou quem ele indicou ao sair)."""
    return KSR.htable.sht_get("room", "team_owner") or LEADER_AOR


def forward_to_team_room():
    """US10/US15: envia o INVITE para a sala team do SEMS. O módulo dialog passa a
    acompanhar o diálogo, para o servidor o poder terminar quando a sala fecha (US15)."""
    KSR.dialog.dlg_manage()
    return forward_to_conference("team")


def members_except(aor):
    """US15: participantes da sala por ordem de entrada, sem `aor`."""
    return [a for a in list_get("room", "members") if a != aor]


def close_team_room():
    """US15: fecha a sala. O Kamailio envia BYE (dlg.terminate_dlg) a cada participante
    e ao SEMS, e recusa com 480 os pedidos que ainda estavam à espera."""
    for aor in list_get("room", "members"):
        data = KSR.htable.sht_get("room", "dlg::" + aor)
        KSR.htable.sht_rm("room", "dlg::" + aor)
        if not data:
            continue
        callid, ftag, ttag = data.split("|")
        cmd = '{"jsonrpc":"2.0","method":"dlg.terminate_dlg","params":["%s","%s","%s"],"id":1}' % (callid, ftag, ttag)
        KSR.jsonrpcs.exec(cmd)
        KSR.info("US15: BYE enviado a %s\n" % aor)
    KSR.htable.sht_sets("room", "team_open", "0")
    KSR.htable.sht_sets("room", "team_owner", "")
    KSR.htable.sht_rm("room", "members")
    KSR.htable.sht_rm("room", "delegate")
    KSR.info("US7/US15: sala de equipa FECHADA\n")
    for aor in list_get("pending", "queue"):
        data = KSR.htable.sht_get("pending", aor)
        KSR.htable.sht_rm("pending", aor)
        if data:
            index, label = (int(x) for x in data.split(":"))
            KSR.htable.sht_sets("pending", "decision::%d:%d" % (index, label), "close")
            KSR.tmx.t_continue(index, label, "resume_team_invite")
    KSR.htable.sht_rm("pending", "queue")


def dtmf_key(body):
    """US10: tecla de um corpo SIP INFO. application/dtmf-relay ("Signal=#") ou
    application/dtmf ("#"); alguns terminais enviam 11 para # e 10 para *."""
    body = body.strip()
    m = re.search(r"Signal\s*=\s*(\S+)", body, re.IGNORECASE)
    key = m.group(1) if m else body.split()[0] if body else ""
    return {"11": "#", "10": "*"}.get(key, key)


# Listas guardadas numa htable como texto separado por vírgulas (partilhadas entre processos)
def list_get(table, key):
    return [a for a in (KSR.htable.sht_get(table, key) or "").split(",") if a]


def list_add(table, key, value):
    items = [a for a in list_get(table, key) if a != value] + [value]
    KSR.htable.sht_sets(table, key, ",".join(items))


def list_remove(table, key, value):
    items = [a for a in list_get(table, key) if a != value]
    if items:
        KSR.htable.sht_sets(table, key, ",".join(items))
    else:
        KSR.htable.sht_rm(table, key)


def list_first(table, key):
    items = list_get(table, key)
    return items[0] if items else ""


def send_message(to_aor, from_aor, text):
    """US9/US15: o Kamailio envia uma SIP MESSAGE (módulo uac). Como outbound proxy usa-se
    o próprio Kamailio, que faz lookup do destino e a encaminha para o terminal."""
    me = "sip:%s:%s" % (pv("$Ri"), pv("$Rp"))
    KSR.pv.sets("$uac_req(method)", "MESSAGE")
    KSR.pv.sets("$uac_req(ruri)", to_aor)
    KSR.pv.sets("$uac_req(turi)", to_aor)
    KSR.pv.sets("$uac_req(furi)", from_aor)
    KSR.pv.sets("$uac_req(ouri)", me)
    KSR.pv.sets("$uac_req(hdrs)", "Content-Type: text/plain\r\n")
    KSR.pv.sets("$uac_req(body)", text)
    KSR.uac.uac_req_send()


def reply(code, reason):
    """Responde sem estado (stateless) ao pedido atual."""
    KSR.sl.send_reply(code, reason)


def forward_to_conference(room):
    """Encaminha o pedido atual para a sala `room` do SEMS (ex.: "common", "team")."""
    KSR.pv.sets("$ru", "sip:%s@%s" % (room, CONF_HOST))
    KSR.rr.record_route()
    return KSR.tm.t_relay()
