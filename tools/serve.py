#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""로컬 확인용 정적 서버 — GitHub Pages 프로젝트 경로(/charcoal-note/)를 그대로 재현한다.
사용: python3 tools/serve.py [port] [docroot]
"""
import functools
import http.server
import os
import socketserver
import sys

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
DOCROOT = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BASE = "/charcoal-note"


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.startswith(BASE):
            path = path[len(BASE):] or "/"
        elif path == "/":
            self.send_response(302)
            self.send_header("Location", BASE + "/")
            self.end_headers()
            return ""
        return super().translate_path(path)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    handler = functools.partial(Handler, directory=DOCROOT)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", PORT), handler) as httpd:
        print("serving", DOCROOT, "at", f"http://127.0.0.1:{PORT}{BASE}/", flush=True)
        httpd.serve_forever()
