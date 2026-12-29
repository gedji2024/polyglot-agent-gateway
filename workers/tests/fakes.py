"""Local stand-ins for the model servers. No test needs a model or the network."""
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
        status, payload = self.server.reply
        self.send_response(status)
        is_stream = isinstance(payload, list)
        self.send_header("Content-Type", "text/event-stream" if is_stream else "application/json")
        self.end_headers()
        if is_stream:
            for item in payload:
                data = item if isinstance(item, str) else json.dumps(item)
                self.wfile.write(f"data: {data}\r\n\r\n".encode())
        else:
            self.wfile.write(json.dumps(payload).encode())

    def log_message(self, *args):
        pass


@contextmanager
def fake_http(status, payload):
    """Serve one fixed reply. A list is sent as server-sent events. Yields (url, requests)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.reply, server.requests = (status, payload), []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", server.requests
    finally:
        server.shutdown()
        server.server_close()
