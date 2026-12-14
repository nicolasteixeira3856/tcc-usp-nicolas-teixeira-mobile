"""Servidor de entradas do TCC: whitelist imutável em RAM, sem proxy ou fallback.

Somente loopback. JSON e imagens usam bytes verificados antes de abrir a porta.
Logs JSONL não incluem IP, cabeçalhos de entrada ou conteúdo do catálogo.
"""

import argparse
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import urllib.parse

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SNAPSHOT = ROOT / "artifacts/data/benchmark_inputs/dummyjson-v1"
ERRORS = {400: b'{"error":"unsupported_query"}\n', 404: b'{"error":"not_in_snapshot"}\n',
          405: b'{"error":"method_not_allowed"}\n'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def rewrite(value, mapping):
    if isinstance(value, dict):
        return {k: rewrite(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [rewrite(v, mapping) for v in value]
    return mapping.get(value, value) if isinstance(value, str) else value


def load_snapshot(folder):
    folder = folder.resolve()
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    if manifest["schema_version"] != 1 or manifest["status"] != "complete":
        raise ValueError("Snapshot incompleto ou esquema desconhecido.")
    if manifest["base_url"] != "http://127.0.0.1:8765":
        raise ValueError("Origem diverge do contrato de transporte.")

    def read(entry):
        path = (folder / entry["path"]).resolve()
        if not path.is_relative_to(folder):
            raise ValueError("Caminho fora do snapshot.")
        data = path.read_bytes()
        if len(data) != entry["bytes"] or sha(data) != entry["sha256"]:
            raise ValueError(f"Hash/tamanho divergente: {entry['path']}")
        return data

    routes = {}
    mapping = {}
    for entry in manifest["images"]:
        mapping[entry["url"]] = manifest["base_url"] + entry["endpoint"]
        routes[entry["endpoint"]] = (read(entry), entry["response_headers"]["content-type"])
    if mapping != manifest["url_map"]:
        raise ValueError("Mapa de imagens inconsistente.")
    for entry in manifest["responses"]:
        original = json.loads(read(entry["original"]))
        data = read(entry)
        if data != canonical_bytes(rewrite(original, mapping)):
            raise ValueError("Resposta derivada não corresponde à transformação original.")
        routes[entry["endpoint"]] = (data, entry["content_type"])
    if len(routes) != len(manifest["images"]) + len(manifest["responses"]):
        raise ValueError("Endpoints duplicados.")
    if {e["endpoint"] for e in manifest["responses"]} != {"/products", f"/products/{manifest['target_product_id']}"}:
        raise ValueError("Endpoints JSON fora do cenário.")
    return manifest, sha(manifest_raw), routes


class SnapshotServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, snapshot, log_path):
        self.manifest, self.manifest_sha256, self.routes = load_snapshot(snapshot)
        self.log_lock = threading.Lock()
        self.sequence = 0
        # Exclusivo: nunca acrescentar uma sessão em log de outra.
        self.log = log_path.open("x", encoding="utf-8")
        try:
            super().__init__(address, SnapshotHandler)
        except Exception:
            self.log.close()
            raise

    def record(self, entry):
        with self.log_lock:
            self.sequence += 1
            entry.update(sequence=self.sequence, time_utc=datetime.now(timezone.utc).isoformat(),
                         snapshot_version=self.manifest["snapshot_version"], manifest_sha256=self.manifest_sha256)
            self.log.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self.log.flush()

    def server_close(self):
        super().server_close()
        self.log.close()


class SnapshotHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def serve(self):
        # Sem normalização/URL decode: queries, traversal e aliases não passam pela whitelist.
        parts = urllib.parse.urlsplit(self.path)
        known = self.path in self.server.routes
        if self.command not in ("GET", "HEAD"):
            status = 405
        elif "?" in self.path or "#" in self.path:
            status = 400
        elif not known:
            status = 404
        else:
            status = 200
        body, content_type = (self.server.routes[self.path] if status == 200
                              else (ERRORS[status], "application/json; charset=utf-8"))
        digest = sha(body)
        # Sem Date/Server variáveis, gzip, Range, redirecionamento, cookie ou 304.
        self.send_response_only(status)
        for key, value in [("Content-Type", content_type), ("Content-Length", str(len(body))),
                           ("Cache-Control", "no-store"), ("Connection", "close"),
                           ("X-Tcc-Body-SHA256", digest),
                           ("X-Tcc-Snapshot", self.server.manifest["snapshot_version"])]:
            self.send_header(key, value)
        if status == 405:
            self.send_header("Allow", "GET, HEAD")
        self.end_headers()
        complete = True
        try:
            if self.command != "HEAD":
                self.wfile.write(body)
                self.wfile.flush()
        except (ConnectionError, OSError):
            complete = False
        self.close_connection = True
        self.server.record({"method": self.command,
                            "endpoint": parts.path if known else "<outside-snapshot>",
                            "query_present": "?" in self.path, "status": status,
                            "body_bytes": 0 if self.command == "HEAD" else len(body),
                            "representation_sha256": digest, "write_completed": complete})

    do_GET = serve
    do_HEAD = serve
    do_POST = serve
    do_PUT = serve
    do_PATCH = serve
    do_DELETE = serve
    do_OPTIONS = serve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--port", type=int, default=8765, help="Porta no host; o Android mantém 8765 por adb reverse.")
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.verify_only:
        manifest, digest, routes = load_snapshot(args.snapshot)
        print(json.dumps({"status": "passed", "manifest_sha256": digest, "routes": len(routes),
                          "snapshot": manifest["snapshot_version"]}))
        return
    with SnapshotServer(("127.0.0.1", args.port), args.snapshot, args.log) as server:
        print(json.dumps({"ready": True, "host": "127.0.0.1", "port": server.server_port,
                          "snapshot": server.manifest["snapshot_version"],
                          "manifest_sha256": server.manifest_sha256}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
