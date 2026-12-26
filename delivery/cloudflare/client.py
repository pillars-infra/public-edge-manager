"""Sign a single PublicEdge operation using the local macOS Keychain helper."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(binding, method="GET", revision="*", data=None):
    url = f"https://{binding}/.well-known/publicedge/control"
    body = json.dumps(data, separators=(",", ":")).encode() if data is not None else b""
    timestamp = str(int(time.time()))
    message = "\n".join(("publicedge-v1", method, url, timestamp, revision,
                         hashlib.sha256(body).hexdigest()))
    signer = Path.home() / "Library/Application Support/Pillars/PublicEdge/operator"
    signature = subprocess.check_output([signer, "sign", binding], input=message, text=True)
    headers = {"User-Agent": "PublicEdge-Operator/1.0", "X-PublicEdge-Timestamp": timestamp, "X-PublicEdge-Revision": revision,
               "X-PublicEdge-Signature": signature.strip(), "Content-Type": "application/json"}
    req = urllib.request.Request(url, body or None, headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=15) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.load(exc)
        except ValueError:
            return exc.code, {"error": "non_json_response"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binding")
    parser.add_argument("method", choices=["GET", "POST", "PUT", "DELETE"])
    parser.add_argument("--revision", default="*")
    parser.add_argument("--data", type=json.loads)
    args = parser.parse_args()
    status, result = call(args.binding, args.method, args.revision, args.data)
    print(json.dumps(result, indent=2))
    raise SystemExit(int(status != 200))
