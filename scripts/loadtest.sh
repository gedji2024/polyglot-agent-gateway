#!/usr/bin/env bash
# Load tests with synthetic workers: no language model, so the numbers describe
# the gateway and its database writes. Client, gateway, workers and PostgreSQL
# share one machine. Uses its own database and its own ports.
#
#   scripts/loadtest.sh results/load/run-1
set -euo pipefail
# shellcheck source=scripts/env.sh
source "$(dirname "$0")/env.sh"
out="$ROOT/${1:?folder for the results}"
mkdir -p "$out"
export PGHOST=127.0.0.1 PGUSER=agw PGPASSWORD=agw
bin="$ROOT/bin"; load="$ROOT/loadclient/target/release/loadclient"
(cd "$ROOT/gateway" && go build -o "$bin/" ./cmd/...)
(cd "$ROOT/loadclient" && cargo build -q --release --locked)

dropdb --if-exists agw_load; createdb agw_load
psql -q -d agw_load -o /dev/null -v ON_ERROR_STOP=1 -f "$ROOT/review/db/structure.sql"
pids=()
stop() { kill "${pids[@]}" 2>/dev/null || true; wait 2>/dev/null || true; pids=(); }
trap stop EXIT

gateway() { # slots queue worker-delay
  "$bin/stubworker" -addr 127.0.0.1:7201 -id stub -delay "$3" -tokens 5 & pids+=($!)
  AGW_DATABASE_URL=postgres://agw:agw@127.0.0.1:5432/agw_load AGW_AGENTS=stub=127.0.0.1:7201 \
    AGW_GRPC_ADDR=127.0.0.1:7200 AGW_HTTP_ADDR=127.0.0.1:7280 AGW_AGENT_SLOTS=$1 AGW_AGENT_QUEUE=$2 \
    "$bin/gateway" 2>"$out/gateway.log" & pids+=($!)
  for _ in $(seq 50); do curl -sf -o /dev/null http://127.0.0.1:7280/healthz && break; sleep 0.1; done
  sleep 1 # let the gateway find its worker
}
shoot() { # file, then arguments of the load client
  local file=$1; shift
  "$load" --gateway http://127.0.0.1:7200 "$@" | tee -a "$out/$file.jsonl"
}

{ date -u +%FT%TZ; git -C "$ROOT" rev-parse HEAD; grep -m1 'model name' /proc/cpuinfo; nproc; free -m | sed -n 2p; } >"$out/machine.txt"

# 1. Fixed capacity: 20 slots of 100 ms, so 200 calls per second at best. The
#    offered load goes from half of that to three times as much.
gateway 20 20 100ms
shoot overload --rate 20 --seconds 3 --label warmup >/dev/null; rm "$out/overload.jsonl"
for _ in 1 2 3; do
  for rate in 100 160 200 300 600; do shoot overload --rate $rate --seconds 10 --label "offered-$rate"; done
done
curl -s http://127.0.0.1:7280/debug/vars | grep agw_ >"$out/overload_counters.txt"
psql -d agw_load -Atc "SELECT status, count(*) FROM calls GROUP BY status" >"$out/overload_stored_calls.txt"
stop

# 2. The same overload with a line so long that nobody is refused.
gateway 20 100000 100ms
for rate in 160 300; do shoot unbounded --rate $rate --seconds 10 --timeout-ms 5000 --label "unbounded-$rate"; done
stop

# 3. Fast worker (1 ms) and plenty of slots: what the gateway itself can carry.
gateway 512 512 1ms
shoot capacity --callers 4 --seconds 3 --label warmup >/dev/null; rm "$out/capacity.jsonl"
for _ in 1 2 3; do
  for callers in 1 8 32 128; do shoot capacity --callers $callers --seconds 10 --label "callers-$callers"; done
done
stop
dropdb agw_load
