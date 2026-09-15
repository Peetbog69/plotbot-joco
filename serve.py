from http.server import HTTPServer, BaseHTTPRequestHandler
import json, sys, os
sys.path.insert(0, "/root/projects/plotbot")
from plotbot_query import generate_report

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            with open("/root/projects/plotbot/dashboard.html", "rb") as f:
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(f.read())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/query":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            addr = body.get("address", "")
            report = generate_report(addr)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(report, default=str).encode())
        else:
            self.send_error(404)

    def log_message(self, *a): pass

port = int(sys.argv[1]) if len(sys.argv) > 1 else 80
print(f"PlotBot: http://0.0.0.0:{port}")
HTTPServer(("0.0.0.0", port), H).serve_forever()
