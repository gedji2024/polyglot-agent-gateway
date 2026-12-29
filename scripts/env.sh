#!/usr/bin/env bash
# shellcheck disable=SC2034 # used by the scripts that source this file
# Sourced by the other scripts. Everything can be overridden from the environment.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export AGW_MODELS="${AGW_MODELS:-$ROOT/models}"
export AGW_LLAMA="${AGW_LLAMA:-$ROOT/models/llama-b13801}"
export AGW_DATABASE_URL="${AGW_DATABASE_URL:-postgres://agw:agw@127.0.0.1:5432/agw}"
export AGW_GRPC_ADDR="${AGW_GRPC_ADDR:-127.0.0.1:7000}"
export AGW_HTTP_ADDR="${AGW_HTTP_ADDR:-127.0.0.1:7080}"
QWEN=qwen2.5-1.5b-instruct-q4_k_m.gguf
BGE=bge-small-en-v1.5-q8_0.gguf
# agent id and port, in the order used everywhere
AGENTS=(direct:7101 plain-rag:7102 llamaindex-rag:7103 haystack-rag:7104
        semantic-kernel:7105 agent-framework:7106 a2a-pair:7107)
