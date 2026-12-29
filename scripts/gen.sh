#!/usr/bin/env bash
# Regenerates protobuf code for Go and Python, and the GraphQL code for Go.
# Needs protoc, protoc-gen-go, protoc-gen-go-grpc and the workers' environment.
set -euo pipefail
cd "$(dirname "$0")/.."
protoc -I proto --go_out=gateway --go_opt=module=github.com/gedji2024/polyglot-agent-gateway/gateway \
  --go-grpc_out=gateway --go-grpc_opt=module=github.com/gedji2024/polyglot-agent-gateway/gateway \
  proto/agentgw/v1/agentgw.proto
workers/.venv/bin/python -m grpc_tools.protoc -I proto --python_out=workers/src/agw_workers/pb \
  --pyi_out=workers/src/agw_workers/pb --grpc_python_out=workers/src/agw_workers/pb proto/agentgw/v1/agentgw.proto
# grpc_tools writes absolute imports; make them relative to our package.
pb=workers/src/agw_workers/pb
mv $pb/agentgw/v1/* $pb/ && rm -r $pb/agentgw
sed -i 's/^from agentgw.v1 import agentgw_pb2/from . import agentgw_pb2/' $pb/agentgw_pb2_grpc.py
touch $pb/__init__.py
(cd gateway && go tool gqlgen generate)
