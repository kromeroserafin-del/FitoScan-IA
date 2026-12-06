"""Serve the frontend on both localhost loopback address families."""
import argparse
from functools import partial
from hashlib import sha256
from os.path import normcase
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import threading
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


FRONTEND_DIR = Path(__file__).resolve().parent
INSTALLATION_ID = sha256(normcase(str(FRONTEND_DIR)).encode("utf-8")).hexdigest()


def find_running_frontend() -> int | None:
    opener = build_opener(ProxyHandler({}))
    for port in (5501, 5500, *range(5502, 5600)):
        try:
            with opener.open(f"http://127.0.0.1:{port}/index.html", timeout=0.2) as response:
                if response.headers.get("X-FitoScan-Frontend") == INSTALLATION_ID:
                    return port
        except (OSError, URLError, ValueError):
            continue
    return None


class FrontendHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        if self.path.split("?", 1)[0].endswith(("/", ".html", ".js", ".css")):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-FitoScan-Frontend", INSTALLATION_ID)
        super().end_headers()


class LocalhostHTTPServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local del frontend FitoScan")
    parser.add_argument("--port", type=int, default=5500)
    parser.add_argument("--find-running", action="store_true")
    args = parser.parse_args()

    if args.find_running:
        port = find_running_frontend()
        if port is not None:
            print(port)
        return

    handler = partial(FrontendHandler, directory=str(FRONTEND_DIR))
    with LocalhostHTTPServer(("::1", args.port), handler) as server:
        with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as ipv4_server:
            print(f"Frontend disponible en http://localhost:{server.server_address[1]}/", flush=True)
            servers = (server, ipv4_server)
            threads = [threading.Thread(target=item.serve_forever, daemon=True) for item in servers]
            try:
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
            finally:
                for item in servers:
                    item.shutdown()


if __name__ == "__main__":
    main()
