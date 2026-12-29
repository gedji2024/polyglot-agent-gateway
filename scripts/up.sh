#!/usr/bin/env bash
# Starts the models, the workers and the gateway in the background. Logs and
# process ids go to run/. Stop everything with scripts/down.sh.
set -euo pipefail
# shellcheck source=scripts/env.sh
source "$(dirname "$0")/env.sh"
mkdir -p "$ROOT/run/log" "$ROOT/bin"

start() { # name command...
  local name=$1; shift
  if [ -f "$ROOT/run/$name.pid" ] && kill -0 "$(cat "$ROOT/run/$name.pid")" 2>/dev/null; then return; fi
  setsid "$@" >"$ROOT/run/log/$name.log" 2>&1 </dev/null &
  echo $! >"$ROOT/run/$name.pid"
}
wait_http() { for _ in $(seq 120); do curl -sf -o /dev/null "$1" && return; sleep 0.5; done; echo "no answer: $1" >&2; exit 1; }
wait_port() { for _ in $(seq 240); do (: </dev/tcp/127.0.0.1/"$1") 2>/dev/null && return; sleep 0.5; done; echo "port $1 closed" >&2; exit 1; }

export LD_LIBRARY_PATH="$AGW_LLAMA${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
start llm "$AGW_LLAMA/llama-server" -m "$AGW_MODELS/$QWEN" --port 8080 -c 8192 -np 2 -t 4 --jinja \
  --no-cache-prompt --cache-ram 0 --alias qwen2.5-1.5b-instruct
start embed "$AGW_LLAMA/llama-server" -m "$AGW_MODELS/$BGE" --embeddings --pooling cls --port 8081 -c 2048 \
  -np 4 -t 4 --alias bge-small-en-v1.5
wait_http http://127.0.0.1:8080/health
wait_http http://127.0.0.1:8081/health

py="$ROOT/workers/.venv/bin/python"
start librarian "$py" -m agw_workers.librarian --port 9900
wait_port 9900
list=()
for entry in "${AGENTS[@]}"; do
  start "worker-${entry%%:*}" "$py" -m agw_workers.server --agent "${entry%%:*}" --port "${entry##*:}"
  list+=("${entry%%:*}=127.0.0.1:${entry##*:}")
done
for entry in "${AGENTS[@]}"; do wait_port "${entry##*:}"; done

AGW_AGENTS=$(IFS=,; echo "${list[*]}")
export AGW_AGENTS
export AGW_AUTO_AGENTS="${AGW_AUTO_AGENTS:-plain-rag,llamaindex-rag,haystack-rag}"
(cd "$ROOT/gateway" && go build -o "$ROOT/bin/gateway" ./cmd/gateway)
start gateway "$ROOT/bin/gateway"
wait_http "http://$AGW_HTTP_ADDR/healthz"
echo "gateway: gRPC $AGW_GRPC_ADDR, GraphQL http://$AGW_HTTP_ADDR/graphql"
