"""Captura pública imutável do DummyJSON; Pillow só inspeciona, não altera imagens.

Uma execução usa diretório novo. Falhas e corpos recebidos permanecem nele;
um conjunto incompleto nunca recebe manifest.json. Não há retry silencioso.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

BASE = "http://127.0.0.1:8765"
HEADERS = {"Accept-Encoding": "identity", "User-Agent": "TccSnapshotCapture/1.0"}
RESPONSE_HEADERS = {"content-type", "content-length", "content-encoding", "date",
                    "etag", "last-modified", "cache-control", "server", "location"}


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rewrite(value, mapping, pointer="", changes=None):
    """Substitui somente strings exatamente presentes no mapa, sem remover campos."""
    if isinstance(value, dict):
        return {k: rewrite(v, mapping, pointer + "/" + k.replace("~", "~0").replace("/", "~1"), changes)
                for k, v in value.items()}
    if isinstance(value, list):
        return [rewrite(v, mapping, f"{pointer}/{i}", changes) for i, v in enumerate(value)]
    if isinstance(value, str) and value in mapping:
        if changes is not None:
            changes.append({"pointer": pointer, "original": value, "local": mapping[value]})
        return mapping[value]
    return value


def derived_bytes(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def capture(url, path, output, events):
    entry = {"url": url, "method": "GET", "query": urllib.parse.urlsplit(url).query,
             "request_headers": HEADERS, "started_at_utc": now(), "path": path}
    try:
        request = urllib.request.Request(url, headers=HEADERS)
        try:
            response = urllib.request.urlopen(request, timeout=45)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            data = response.read()
            entry.update(status=response.status, final_url=response.url,
                         response_headers={k.lower(): v for k, v in response.headers.items()
                                           if k.lower() in RESPONSE_HEADERS},
                         bytes=len(data), sha256=sha(data), finished_at_utc=now())
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if entry["status"] != 200:
            raise ValueError(f"HTTP {entry['status']}: {url}")
        if entry["response_headers"].get("content-encoding", "identity") != "identity":
            raise ValueError("Content-Encoding inesperado; corpo preservado, captura abortada.")
        return entry, data
    except Exception as error:
        entry["failure"] = str(error)
        raise
    finally:
        events.append(entry)
        write_json(output / "capture_requests.json", events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    events = []
    try:
        catalog_entry, raw = capture("https://dummyjson.com/products", "original/products.json", output, events)
        catalog = json.loads(raw)
        products = catalog["products"]
        ids = [p["id"] for p in products]
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("Catálogo vazio ou com IDs duplicados.")
        product_id = ids[0]
        detail_entry, raw = capture(f"https://dummyjson.com/products/{product_id}",
                                    f"original/product-{product_id}.json", output, events)
        detail = json.loads(raw)
        if detail != products[0]:
            raise ValueError("O detalhe diverge do primeiro item capturado; preservar e investigar drift.")
        # Todas as thumbnails e galerias desses produtos, mesmo as galerias não usadas pela UI.
        urls = sorted({url for p in products + [detail] for url in [p["thumbnail"], *p["images"]]})
        images, mapping = [], {}
        for index, url in enumerate(urls, 1):
            if urllib.parse.urlsplit(url).scheme != "https":
                raise ValueError(f"Origem de imagem não HTTPS: {url}")
            key = sha(url.encode("utf-8"))
            entry, data = capture(url, f"images/{key}.bin", output, events)
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                entry.update(width=img.width, height=img.height, format=img.format,
                             frames=getattr(img, "n_frames", 1))
            if not entry["response_headers"].get("content-type", "").startswith("image/"):
                raise ValueError(f"Content-Type não é imagem: {url}")
            entry["endpoint"] = f"/images/{key}"
            mapping[url] = BASE + entry["endpoint"]
            images.append(entry)
            print(f"Imagem {index}/{len(urls)}: {entry['bytes']} bytes", flush=True)
        responses = []
        for entry, value, endpoint, name in [
            (catalog_entry, catalog, "/products", "products.json"),
            (detail_entry, detail, f"/products/{product_id}", f"product-{product_id}.json"),
        ]:
            changes = []
            data = derived_bytes(rewrite(value, mapping, changes=changes))
            path = f"derived/{name}"
            (output / "derived").mkdir(exist_ok=True)
            (output / path).write_bytes(data)
            responses.append({"endpoint": endpoint, "original": entry, "path": path,
                              "bytes": len(data), "sha256": sha(data), "status": 200,
                              "content_type": "application/json; charset=utf-8", "changes": changes})
        manifest = {"schema_version": 1, "snapshot_version": args.version, "created_at_utc": now(),
                    "status": "complete", "base_url": BASE, "catalog_ids": ids,
                    "catalog_metadata": {k: catalog[k] for k in ("total", "skip", "limit")},
                    "target_product_id": product_id,
                    "selection": "Primeiro item de /products sem query, antes de qualquer benchmark.",
                    "responses": responses, "images": images, "url_map": mapping,
                    "transformation": {"algorithm": "exact-string-recursive-v1",
                                       "json": "UTF-8, ensure_ascii=False, separators=(',', ':'), LF final",
                                       "capture_script_sha256": sha(Path(__file__).read_bytes())},
                    "sources": ["https://dummyjson.com/docs/products"],
                    "limits": ["Dados de exemplo públicos do DummyJSON, não clientes reais.",
                               "Bytes do corpo HTTP, sem envelope TLS/chunked; Accept-Encoding identity.",
                               "Sem reamostragem, recodificação ou substituição de imagens.",
                               "Galerias preservadas; a UI atual usa somente thumbnail."]}
        write_json(output / "manifest.json", manifest)
        print(json.dumps({"snapshot": args.version, "products": len(ids), "images": len(images),
                          "manifest_sha256": sha((output / "manifest.json").read_bytes())}))
    except Exception as error:
        write_json(output / "capture_failure.json", {"failed_at_utc": now(), "error": str(error)})
        raise


if __name__ == "__main__":
    main()
