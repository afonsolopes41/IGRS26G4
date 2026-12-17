import concurrent.futures
import os
import re
import subprocess
import time

import redis

import grpc
from gnmi import gnmi_pb2 as pb
from gnmi import gnmi_pb2_grpc as rpc

KPI_PATHS = {
    "successful-registrations": "successful_registrations",
    "forbidden-accesses": "forbidden_accesses",
    "team-requests-accepted": "team_requests_accepted",
    "team-requests-rejected": "team_requests_rejected",
    "total-conferences": "total_conferences",
    "failed-conferences": "failed_conferences",
}

def path_to_string(path):
    names = []
    for elem in path.elem:
        name = elem.name
        if name.startswith("conferencecontrol_kpis:"):
            name = name.split(":", 1)[1]
        names.append(name)
    return names

redis_client = redis.Redis(
    host="sipnet.redis",
    port=6379,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2
)

def read_persistent_kpi(key):
    try:
        value = redis_client.get("kpi:" + key)

        if value is None:
            raise RuntimeError("KPI persistente inexistente: " + key)

        value = int(value)

    except redis.RedisError as error:
        raise RuntimeError(
            "Erro ao consultar Redis: " + key
        ) from error

    except ValueError as error:
        raise RuntimeError(
            "Valor invalido no Redis: " + key
        ) from error

    if not 0 <= value < 1 << 64:
        raise RuntimeError("Valor invalido para o KPI: " + key)

    return value

def read_kpi(key, timeout):
    try:
        result = subprocess.run(
            [
                os.getenv("KAMCMD", "kamcmd"),
                "-s",
                os.getenv("KAMAILIO_RPC_SOCKET", "tcp:127.0.0.1:2046"),
                "htable.get",
                "kpi",
                key,
            ],
            check=False, #True
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        value = int(result.stdout.split("value:", 1)[1].split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
        raise RuntimeError("Não foi possível ler o KPI {}".format(key)) from error

    if not 0 <= value < 1 << 64:
        raise RuntimeError("Valor inválido para o KPI {}".format(key))

    return value

class KpiGnmiService(rpc.gNMIServicer):
    def Capabilities(self, request, context):
        return pb.CapabilityResponse(
            supported_models=[
                pb.ModelData(
                    name="conferencecontrol_kpis",
                    organization="IGRS 2026/27 - Grupo 4",
                )
            ],
            supported_encodings=[pb.JSON_IETF, pb.PROTO],
            gnmi_version="0.10.0",
        )

    def Get(self, request, context):
        response = pb.GetResponse()

        for requested_path in request.path:
            names = path_to_string(request.prefix) + path_to_string(requested_path)

            if len(names) == 1 and names[0] in ("kpis", "persistent-kpis"):
                origem = names[0]
                kpis = tuple(KPI_PATHS)

            elif (
                len(names) == 2
                and names[0] in ("kpis", "persistent-kpis")
                and names[1] in KPI_PATHS
            ):
                origem = names[0]
                kpis = (names[1],)

            else:
                context.abort(
                    grpc.StatusCode.NOT_FOUND,
                    "Path desconhecido: /" + "/".join(names)
                )

            notification = response.notification.add(timestamp=time.time_ns())

            for path_name in kpis:
                key = KPI_PATHS[path_name]

                try:
                    if origem == "kpis":
                        value = read_kpi(key, context.time_remaining())
                    else:
                        value = read_persistent_kpi(key)

                except RuntimeError as error:
                    context.abort(grpc.StatusCode.UNAVAILABLE, str(error))

                update = notification.update.add()
                update.path.elem.add(name=origem)
                update.path.elem.add(name=path_name)
                update.val.uint_val = value

        return response
    
    def Set(self, request, context):
        context.abort(grpc.StatusCode.UNIMPLEMENTED, "KPI paths are read-only")

    def Subscribe(self, request_iterator, context):
        context.abort(grpc.StatusCode.UNIMPLEMENTED, "Subscribe is not implemented")

def gnmi_server():
    server = grpc.server(concurrent.futures.ThreadPoolExecutor(max_workers=10))
    rpc.add_gNMIServicer_to_server(KpiGnmiService(), server)
    server.add_insecure_port("0.0.0.0:57400")
    server.start()
    print("gNMI KPI server listening on 0.0.0.0:57400")
    server.wait_for_termination()

