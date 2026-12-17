FROM ghcr.io/kamailio/kamailio:6.0.3-focal

USER root

RUN apt-get update && \
    apt-get install -y redis-tools python3-pip && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install redis

RUN python3 -m pip install --no-cache-dir grpcio-tools==1.62.3

WORKDIR /opt/gnmi
COPY src/gnmi/proto ./proto
RUN python3 -m grpc_tools.protoc \
    -I ./proto \
    --python_out=. \
    --grpc_python_out=. \
    ./proto/gnmi/gnmi.proto \
    ./proto/gnmi_ext/gnmi_ext.proto
    
ENV PYTHONPATH="/opt/gnmi"