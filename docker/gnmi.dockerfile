FROM kamailio:igrs_2026

USER root
RUN python3 -m pip install --no-cache-dir grpcio-tools==1.62.3

WORKDIR /app
COPY src/gnmi/proto ./proto
RUN python3 -m grpc_tools.protoc \
    -I ./proto \
    --python_out=. \
    --grpc_python_out=. \
    ./proto/gnmi/gnmi.proto \
    ./proto/gnmi_ext/gnmi_ext.proto

COPY src/gnmi/gnmi_server.py ./gnmi_server.py

ENTRYPOINT ["python3", "/app/gnmi_server.py"]
