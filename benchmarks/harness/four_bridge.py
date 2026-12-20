"""Loopback HTTP in a networkless trial. One request at a time over podman exec stdio."""

import base64
from http.server import BaseHTTPRequestHandler, HTTPServer


class Bridge(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        data = self.rfile.read(int(self.headers["Content-Length"]))
        print(base64.b64encode(data).decode(), flush=True)
        status, content_type = input().split(" ", 1)
        self.send_response(int(status))
        self.send_header("Content-Type", content_type)
        self.end_headers()
        while chunk := input():
            self.wfile.write(base64.b64decode(chunk))


if __name__ == "__main__":
    with HTTPServer(("127.0.0.1", 0), Bridge) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
