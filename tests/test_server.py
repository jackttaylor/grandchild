"""The development server used by `grandchild --serve` and the interface tests."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from grandchild.app import make_server


@pytest.fixture
def server(api):
    srv = make_server(api, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def post(url, args=()):
    req = urllib.request.Request(url, data=json.dumps(list(args)).encode(), method="POST")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_serves_the_page_and_bridge(server):
    with urllib.request.urlopen(server + "/") as r:
        assert b"Grandchild" in r.read()
    with urllib.request.urlopen(server + "/bridge.js") as r:
        assert b"GRANDCHILD_HTTP = true" in r.read()


def test_calls_api_methods(server):
    assert post(server + "/api/get_overview")["score"] > 0
    assert post(server + "/api/set_startup", ["steam", False])["ok"]


def test_refuses_private_and_unknown_methods(server):
    for name in ("_backend", "__init__", "nope"):
        with pytest.raises(urllib.error.HTTPError) as e:
            post(server + "/api/" + name)
        assert e.value.code == 404


def test_cannot_read_files_outside_the_web_folder(server):
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(server + "/../api.py")
    assert e.value.code == 404
