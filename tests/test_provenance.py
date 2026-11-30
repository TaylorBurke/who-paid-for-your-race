import hashlib
import http.server
import json
import threading
import zipfile

import pytest

from wpfyr import provenance
from wpfyr.paths import raw_dir

BODY = b"hello,world\n" * 1000
hits = []


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        hits.append((self.path, self.headers.get("User-Agent")))
        self.send_response(200)
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    hits.clear()
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("WPFYR_RAW_DIR", str(tmp_path / "raw"))
    return tmp_path / "manifest.json"


def test_raw_dir_env_and_default(monkeypatch):
    monkeypatch.setenv("WPFYR_RAW_DIR", "/some/where")
    assert str(raw_dir()) == "/some/where"
    monkeypatch.setenv("WPFYR_RAW_DIR", "")
    assert raw_dir().parts[-2:] == ("data", "raw")
    monkeypatch.delenv("WPFYR_RAW_DIR")
    assert raw_dir().parts[-2:] == ("data", "raw")


def test_download_records_manifest(server, env):
    p = provenance.download(server + "/a.csv", "fec/a.csv", license="Public domain", notes="n", manifest_path=env)
    assert p.read_bytes() == BODY
    e = json.loads(env.read_text())["files"]["fec/a.csv"]
    assert e["url"] == server + "/a.csv"
    assert e["bytes"] == len(BODY)
    assert e["sha256"] == hashlib.sha256(BODY).hexdigest()
    assert e["license"] == "Public domain" and e["notes"] == "n"
    assert e["retrieved_at"].endswith("+00:00")
    assert hits[0][1] == provenance.USER_AGENT


def test_cache_skip_and_force_and_redownload_on_mismatch(server, env):
    kw = dict(license="PD", manifest_path=env)
    p = provenance.download(server + "/a", "a.bin", **kw)
    provenance.download(server + "/a", "a.bin", **kw)
    assert len(hits) == 1
    provenance.download(server + "/a", "a.bin", force=True, **kw)
    assert len(hits) == 2
    p.write_bytes(b"corrupt")
    provenance.download(server + "/a", "a.bin", **kw)
    assert len(hits) == 3 and p.read_bytes() == BODY


def test_license_required_and_path_escape(server, env):
    with pytest.raises(ValueError):
        provenance.download(server + "/a", "a.bin", license="", manifest_path=env)
    with pytest.raises(ValueError):
        provenance.download(server + "/a", "../evil.bin", license="PD", manifest_path=env)


def test_failed_download_leaves_no_partial(env):
    with pytest.raises(Exception):
        provenance.download("http://127.0.0.1:1/nope", "x.bin", license="PD", manifest_path=env)
    assert not env.exists()
    assert not list(raw_dir().glob("*"))


def test_zip_members(tmp_path):
    z = tmp_path / "t.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.txt", "AAA")
        zf.writestr("sub/b.txt", "BBB")
    with provenance.open_zip_member(z, "sub/b.txt") as f:
        assert f.read() == b"BBB"
    with pytest.raises(ValueError):
        with provenance.open_zip_member(z):
            pass
    out = provenance.extract_zip_member(z, "sub/b.txt", tmp_path / "out")
    assert out.read_text() == "BBB"


def test_rel_key_rejects_dotdot_escape(tmp_path):
    import pytest
    from wpfyr.provenance import _rel_key

    base = tmp_path / "raw"
    base.mkdir()
    for bad in ("fec/../../evil.bin", "..", str(base / "a" / ".." / ".." / "evil.bin"), str(tmp_path / "other.bin")):
        with pytest.raises(ValueError):
            _rel_key(bad, base)
    assert _rel_key("fec/../fec/cn.zip", base) == "fec/cn.zip"
    assert _rel_key(base / "fec" / "cn.zip", base) == "fec/cn.zip"
