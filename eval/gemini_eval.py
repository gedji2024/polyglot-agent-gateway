"""Asks Gemini the evaluation questions, through the REST API. Standard library only.

    python3 eval/gemini_eval.py --dry-run   # local fake server, no network
    python3 eval/gemini_eval.py             # real calls

The prompts were prepared beforehand (eval/gemini_prompts, made by prepare_gemini.py)
with the same questions, passages and wording as the `plain-rag` agent, so neither the
embedding model nor the gateway is needed. Latency is therefore not comparable with the
other agents.

Authentication: --auth none sends no key, for a proxy that adds it (HTTPS_PROXY is
respected if its own address starts with http://). --auth key reads GEMINI_API_KEY. The key is sent as the `key` parameter and
is removed from every message before it is printed or saved.

At most --max-calls HTTP requests are sent, retries included. Running the same command
again asks only the questions that have no answer yet: with two models and 30 questions,
run it at least twice. Results go to results/agents/<label>-<model>.
"""
import argparse
import contextlib
import http.client
import http.server
import json
import os
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import score

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE_URL = "https://aiplatform.googleapis.com"
MODELS = ["gemini-3.5-flash", "gemini-3.1-flash-lite"]
RETRIED = {429, 500, 502, 503, 504}


class Stop(Exception):
    """No further call can help: budget used, or a refusal such as a wrong key."""


class Client:
    """Sends requests one by one, spaced in time. One client, so one budget, for all models."""

    def __init__(self, base_url, key, per_minute, max_calls, use_proxy=True, sleep=time.sleep):
        self.base_url = base_url
        proxies = [] if use_proxy else [urllib.request.ProxyHandler({})]
        self.opener = urllib.request.build_opener(*proxies)  # by default HTTPS_PROXY is respected
        self.key = key
        self.interval = 60 / per_minute
        self.left = max_calls
        self.sleep = sleep
        self.next_start = 0.0

    def redact(self, text):
        for secret in filter(None, (self.key, urllib.parse.quote_plus(self.key))):
            text = text.replace(secret, "[key removed]")
        return text

    def generate(self, model, body):
        """Returns (reply, attempts, seconds of the last attempt)."""
        for attempt in range(1, 6):
            if self.left == 0:
                raise Stop("the maximum number of calls is reached")
            self.sleep(max(0.0, self.next_start - time.monotonic()))
            self.left -= 1
            begin = time.monotonic()
            self.next_start = begin + self.interval
            url = f"{self.base_url}/v1/publishers/google/models/{urllib.parse.quote(model)}:generateContent"
            if self.key:
                url += "?" + urllib.parse.urlencode({"key": self.key})
            request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
            try:
                with self.opener.open(request, timeout=60) as response:
                    return json.load(response), attempt, time.monotonic() - begin
            except urllib.error.HTTPError as error:
                detail = self.redact(error.read().decode(errors="replace"))[:500]
                if error.code not in RETRIED:
                    raise Stop(f"HTTP {error.code}: {detail}") from None
                message, wait = f"HTTP {error.code}", error.headers.get("Retry-After", "")
                wait = float(wait) if wait.isdigit() else 5 * 2**attempt
            except (OSError, http.client.HTTPException) as error:  # URLError is an OSError
                message, wait = self.redact(repr(error)), 5 * 2**attempt
            print(f"  {message}, attempt {attempt}, waiting {wait:.0f} s", file=sys.stderr)
            self.next_start = max(self.next_start, time.monotonic() + wait)
        raise Stop("five attempts failed for the same question")


def unsupported_proxy(base_url):
    """urllib talks to a proxy in clear text, so a proxy reached over TLS never answers it."""
    target = urllib.parse.urlsplit(base_url)
    proxy = urllib.request.getproxies().get(target.scheme, "")
    return proxy.lower().startswith("https://") and not urllib.request.proxy_bypass(target.hostname)


def body_for(prompt, thinking):
    # Thinking tokens count against maxOutputTokens, hence the lowest level by default.
    config = {"temperature": 0, "seed": 42, "maxOutputTokens": 120,
              "thinkingConfig": {"thinkingLevel": thinking}}
    return {"systemInstruction": {"parts": [{"text": prompt["system"]}]},
            "contents": [{"role": "user", "parts": [{"text": prompt["user"]}]}], "generationConfig": config}


def row_for(prompt, reply, attempts, seconds):
    candidate = (reply.get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    usage = reply.get("usageMetadata", {})
    reason = candidate.get("finishReason") or reply.get("promptFeedback", {}).get("blockReason")
    return {"question_id": prompt["question_id"], "agent_id": "gemini-rag", "status": "OK" if text else "BLOCKED",
            "error": "" if text else f"no text, reason: {reason}", "answer": text, "passages": prompt["passages"],
            "latency_ms": round(seconds * 1000), "first_token_ms": 0, "attempts": attempts,
            "finish_reason": reason, "prompt_tokens": usage.get("promptTokenCount", 0),
            "completion_tokens": usage.get("candidatesTokenCount", 0),
            "thinking_tokens": usage.get("thoughtsTokenCount", 0), "raw": reply}


@contextlib.contextmanager
def fake_gemini(refuse=(2,), code=429):
    """A local server that answers like the API, and with an error on the given calls."""
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, body))
            refused = len(seen) in refuse
            reply = {"error": {"code": code, "message": "refused by the fake server"}} if refused else {
                "candidates": [{"content": {"role": "model", "parts": [{"text": "FAKE ANSWER"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2, "totalTokenCount": 12}}
            data = json.dumps(reply).encode()
            self.send_response(code if refused else 200)
            if refused:
                self.send_header("Retry-After", "0")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()
        server.server_close()


def run(client, prompts, model, thinking, out, meta):
    """Asks what is missing, saving after each reply. Returns the reason for stopping early, or ""."""
    out.mkdir(parents=True, exist_ok=True)
    path = out / "rows.jsonl"
    rows = [json.loads(line) for line in path.open()] if path.exists() else []
    done = {row["question_id"] for row in rows}
    stopped = ""
    with path.open("a") as file:
        for prompt in prompts:
            if prompt["question_id"] in done:
                continue
            try:
                row = row_for(prompt, *client.generate(model, body_for(prompt, thinking)))
            except Stop as reason:
                stopped = str(reason)
                break
            rows.append(row)
            file.write(json.dumps(row) + "\n")
            file.flush()
            print(row["question_id"], row["status"], row["latency_ms"], "ms", row["answer"][:70].replace("\n", " "))
    (out / "meta.json").write_text(json.dumps(meta | {"model": model, "thinking": thinking, "answered": len(rows), "complete": len(rows) == len(prompts), "stopped": stopped}, indent=1) + "\n")
    return stopped


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "heldout"], default="heldout")
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--thinking", choices=["MINIMAL", "LOW", "MEDIUM", "HIGH"], default="MINIMAL",
                        help="gemini-3.1-pro-preview does not accept MINIMAL")
    parser.add_argument("--auth", choices=["none", "key"], default="none")
    parser.add_argument("--label", default="heldout-1")
    parser.add_argument("--per-minute", type=float, default=8)
    parser.add_argument("--max-calls", type=int, default=30)
    parser.add_argument("--base-url", default=BASE_URL)
    parser.add_argument("--dry-run", action="store_true", help="use a local fake server; results go to run/")
    args = parser.parse_args()
    if not 0 < args.max_calls <= 30 or args.per_minute <= 0:
        parser.error("--max-calls must be 1 to 30, and --per-minute above 0")
    key = os.environ.get("GEMINI_API_KEY", "") if args.auth == "key" else ""
    if args.auth == "key" and not key and not args.dry_run:
        parser.error("GEMINI_API_KEY is not set")
    if not args.dry_run and unsupported_proxy(args.base_url):
        parser.error("the proxy address starts with https://, which urllib does not support; use an http:// "
                     "proxy, or --base-url with a local relay (docs/GEMINI.md)")

    prompts = [json.loads(line) for line in (ROOT / f"eval/gemini_prompts/{args.split}.jsonl").open()]
    questions = {q["id"]: q for q in map(json.loads, (ROOT / f"eval/questions/{args.split}.jsonl").open())}
    meta = {"split": args.split, "synthetic": args.dry_run, "auth": args.auth,
            "last_run": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    if args.dry_run:
        folder, server = ROOT / "run" / f"gemini-dry-run-{time.time_ns()}", fake_gemini()
        print("DRY RUN: every answer below is fake.")
    else:
        folder, server = ROOT / "results" / "agents", contextlib.nullcontext((args.base_url, None))
    with server as (url, _):
        client = Client(url, key, 100_000 if args.dry_run else args.per_minute, args.max_calls,
                        use_proxy=not args.dry_run)
        for model in args.models:
            out = folder / f"{args.label}-{model}"
            stopped = run(client, prompts, model, args.thinking, out, meta)
            rows = [json.loads(line) for line in (out / "rows.jsonl").open()]
            summary = score.summarize(questions, rows) if rows else {"agents": {}}
            (out / "summary.json").write_text(json.dumps(summary | {"synthetic": args.dry_run}, indent=1) + "\n")
            print(f"{model}: {len(rows)} of {len(prompts)} questions, saved in {out}")
            if stopped:
                sys.exit(f"stopped early: {stopped}. Run the same command again to continue.")


if __name__ == "__main__":
    main()
