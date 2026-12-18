"""Exercise an initially unused probe path. No writes to canonical routes."""
import json
import sys
import urllib.error
import urllib.request

from client import NoRedirect, call

opener = urllib.request.build_opener(NoRedirect)
opener.addheaders = [("User-Agent", "PublicEdge-Operator/1.0")]


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def probe(binding, revision, target=None):
    url = "https://" + binding
    try:
        with opener.open(url + "/probe", timeout=15) as response:
            require(target is not None, "probe already in use")
            require(response.geturl() == url + "/probe", "unexpected redirect")
            require(response.headers.get("X-PublicEdge-Revision") == revision, "revision mismatch")
            payload = json.load(response)
        with opener.open(url + target, timeout=15) as direct:
            require(json.load(direct) == payload, "response mismatch")
        print("read", target, revision)
    except urllib.error.HTTPError as exc:
        require(target is None and exc.code == 404, str(exc))


def verify(binding):
    code, original = call(binding)
    require(code == 200, f"GET {code}")
    rev = original["revision"]
    probe(binding, rev)
    for path in ["/healthz", "/openapi.json"]:
        data = {"path": "/probe", "target": path}
        code, plan = call(binding, "POST", rev, data)
        require(code == 200 and plan["planned"], f"POST {code}")
        require(call(binding)[1]["revision"] == rev, "plan mutated state")
        code, saved = call(binding, "PUT", rev, data)
        require(code == 200 and saved["config"] == plan["config"], f"PUT {code}")
        require(call(binding, "PUT", rev, data)[0] == 409, "stale revision accepted")
        rev = saved["revision"]
        current = call(binding)[1]
        require(current["revision"] == rev and current["config"] == saved["config"], "readback mismatch")
        probe(binding, rev, path)
        print("plan, commit, stale conflict and readback verified")
    code, restored = call(binding, "DELETE", rev, {"path": "/probe"})
    require(code == 200 and restored["config"] == original["config"], "delete mismatch")
    probe(binding, restored["revision"])
    require(call(binding)[1]["revision"] == restored["revision"], "final revision mismatch")
    print("probe deleted", restored["revision"])


if __name__ == "__main__":
    verify(sys.argv[1])
