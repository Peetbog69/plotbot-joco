#!/usr/bin/env python3
"""
PlotBot Server — wraps plotbot_query.py as a web API.
Run: python3 server.py
Then open http://localhost:8090
"""

import http.server
import json
import os
import sys
from urllib.parse import urlparse, parse_qs

# Add project dir to path so we can import plotbot_query
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plotbot_query

DASHBOARD_HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
PORT = 8090


class PlotBotHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/" or self.path == "/dashboard.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            with open(DASHBOARD_HTML, "rb") as f:
                self.wfile.write(f.read())
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "service": "PlotBot"}).encode())
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/query":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length)
            params = json.loads(body)
            address = params.get("address", "").strip()

            if not address:
                self._json_error(400, "No address provided")
                return

            try:
                report = plotbot_query.generate_report(address)
                report["report_text"] = plotbot_query.format_report_text(report)
                self._json_response(report)
            except Exception as e:
                self._json_error(500, str(e))
        else:
            self._json_error(404, "Not found")

    def _json_response(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data, default=str).encode())

    def _json_error(self, code, message):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps({"error": message}).encode())

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print(f"📐 PlotBot Server running on http://localhost:{PORT}")
    httpd = http.server.HTTPServer(("0.0.0.0", PORT), PlotBotHandler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n📐 PlotBot Server stopped.")