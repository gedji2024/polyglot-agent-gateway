#!/usr/bin/env bash
# Prepares everything on Ubuntu: model files, llama.cpp, database roles, packages.
# Needs Go, Rust, Ruby 3.4, uv and PostgreSQL already installed. About 1.3 GB of downloads.
set -euo pipefail
# shellcheck source=scripts/env.sh
source "$(dirname "$0")/env.sh"

fetch() { # url file sha256
  [ -f "$2" ] || curl -fL --retry 3 -o "$2.part" "$1"
  [ -f "$2" ] || mv "$2.part" "$2"
  echo "$3  $2" | sha256sum -c -
}

mkdir -p "$AGW_MODELS"
HF=https://huggingface.co
fetch "$HF/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/$QWEN" \
  "$AGW_MODELS/$QWEN" 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e
fetch "$HF/CompendiumLabs/bge-small-en-v1.5-gguf/resolve/d32f8c040ea3b516330eeb75b72bcc2d3a780ab7/$BGE" \
  "$AGW_MODELS/$BGE" ec38e8da142596baa913124ae50550de284b6916bf59577ef2f0cb9660c2f514
if [ ! -x "$AGW_LLAMA/llama-server" ]; then
  fetch https://github.com/ggml-org/llama.cpp/releases/download/b13801/llama-b13801-bin-ubuntu-x64.tar.gz \
    "$AGW_MODELS/llama.tar.gz" 55a4deab44cd11f9543c1f081e48155137dcc11d4a887116a86aa85b0e85b48f
  mkdir -p "$AGW_LLAMA" && tar -xzf "$AGW_MODELS/llama.tar.gz" -C "$AGW_LLAMA" --strip-components=1
fi

# Local development passwords, for a database that listens on this machine only.
# agw_test is a superuser because Rails switches foreign keys off to load fixtures.
sudo -u postgres psql -v ON_ERROR_STOP=1 -q <<'SQL'
SELECT 'CREATE ROLE agw LOGIN CREATEDB PASSWORD ''agw''' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agw') \gexec
SELECT 'CREATE ROLE agw_test LOGIN SUPERUSER PASSWORD ''agw_test''' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agw_test') \gexec
SQL

(cd "$ROOT/workers" && uv sync --frozen)
(cd "$ROOT/review" && bundle install && bin/rails db:prepare)
(cd "$ROOT/gateway" && go build -o ../bin/ ./cmd/...)
(cd "$ROOT/loadclient" && cargo build --release --locked)
