"""Sends one question set through the gateway and saves every reply.

    workers/.venv/bin/python eval/run_eval.py --split dev --label dev-1

One question at a time, one agent at a time. The order of the agents rotates from
one question to the next, so no agent always goes first. Nothing is scored here.
"""
import argparse
import json
import pathlib
import platform
import subprocess
import time

import grpc

from agw_workers.pb import agentgw_pb2 as pb
from agw_workers.pb import agentgw_pb2_grpc as pb_grpc

ROOT = pathlib.Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def cpu_name():
    lines = pathlib.Path("/proc/cpuinfo").read_text().splitlines()
    return next((line.split(":")[1].strip() for line in lines if "model name" in line), "")


def ask(stub, question, agent_id, label):
    row = {"question_id": question["id"], "agent_id": agent_id, "passages": []}
    begin = time.perf_counter()
    try:
        request = pb.AskRequest(question=question["question"], agent_id=agent_id, run_label=label,
                                question_ref=question["id"])
        for event in stub.Ask(request, timeout=180):
            row["call_id"] = event.call_id
            kind = event.WhichOneof("event")
            if kind == "retrieved":
                row["passages"] = [{"doc_id": p.doc_id, "chunk_id": p.chunk_id, "rank": p.rank}
                                   for p in event.retrieved.passages]
            elif kind == "result":
                r = event.result
                row |= {"status": r.status, "error": r.error, "answer": r.final.text,
                        "latency_ms": r.latency_ms, "first_token_ms": r.first_token_ms, "queue_ms": r.queue_ms,
                        "prompt_tokens": r.final.prompt_tokens, "completion_tokens": r.final.completion_tokens,
                        "model_calls": r.final.model_calls, "notes": dict(r.final.notes)}
    except grpc.RpcError as error:
        row |= {"status": error.code().name, "error": error.details(), "answer": ""}
    row["client_ms"] = round((time.perf_counter() - begin) * 1000)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "heldout"], required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--gateway", default="127.0.0.1:7000")
    args = parser.parse_args()

    questions = [json.loads(line) for line in (ROOT / f"eval/questions/{args.split}.jsonl").open()]
    out = ROOT / "results" / "agents" / args.label
    out.mkdir(parents=True)  # an existing label is an error: results are never overwritten
    with grpc.insecure_channel(args.gateway) as channel:
        stub = pb_grpc.GatewayStub(channel)
        statuses = stub.ListAgents(pb.ListAgentsRequest(), timeout=30).agents
        agents = [s.info.agent_id for s in statuses if s.available]
        (out / "meta.json").write_text(json.dumps({
            "split": args.split, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "commit": git("rev-parse", "HEAD"), "uncommitted_files": git("status", "--porcelain").splitlines(),
            "cpu": cpu_name(),
            "python": platform.python_version(),
            "agents": [{"agent_id": s.info.agent_id, "framework": s.info.framework,
                        "version": s.info.framework_version, "model": s.info.model,
                        "available": s.available} for s in statuses]}, indent=1) + "\n")
        with (out / "rows.jsonl").open("w") as rows:
            for number, question in enumerate(questions):
                turn = number % len(agents)
                for agent_id in agents[turn:] + agents[:turn]:
                    row = ask(stub, question, agent_id, args.label)
                    rows.write(json.dumps(row) + "\n")
                    rows.flush()
                    print(question["id"], agent_id, row["status"], row["client_ms"], row["answer"][:70].replace("\n", " "),
                          flush=True)


if __name__ == "__main__":
    main()
