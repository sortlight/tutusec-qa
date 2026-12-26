import asyncio
import base64
import importlib.util
import socket
import time
from pathlib import Path

import pytest
import yaml

from tutusec import safe_yaml
from tutusec import security as sec
from tutusec.config import Settings, get_settings
from tutusec.security import seal, unseal


def resolves_to(monkeypatch, ip):
    fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
    monkeypatch.setattr(sec.socket, "getaddrinfo", lambda h, p, **k: [(fam, 1, 6, "", (ip, p))])


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.9", "100.64.0.1", "0.0.0.0", "::1", "fd00::1", "::ffff:10.0.0.1", "64:ff9b::a00:1", "224.0.0.1"])
def test_private_addresses_are_refused(monkeypatch, ip):
    resolves_to(monkeypatch, ip)
    with pytest.raises(sec.TargetError, match="blocked"):
        sec.check_target("https://looks-public.example/")


@pytest.mark.parametrize("ip", ["169.254.169.254", "fe80::1"])
def test_metadata_addresses_are_refused_even_when_allowlisted(monkeypatch, ip):
    resolves_to(monkeypatch, ip)
    with pytest.raises(sec.TargetError, match="never be tested"):
        sec.check_target("http://localhost:9911/")


def test_public_and_allowlisted_targets(monkeypatch):
    resolves_to(monkeypatch, "8.8.8.8")
    assert sec.check_target("https://example.com/") == {"host": "example.com", "port": 443, "private": False}
    resolves_to(monkeypatch, "127.0.0.1")
    assert sec.check_target("http://localhost:9911/")["private"] is True
    with pytest.raises(sec.TargetError):
        sec.check_target("http://localhost:9912/")


@pytest.mark.parametrize("url", ["ftp://example.com", "file:///etc/passwd", "javascript:alert(1)", "https://user:pw@example.com", "https://example.com:99999"])
def test_bad_addresses(url):
    with pytest.raises(sec.TargetError):
        sec.split_target(url)


def test_signed_tokens():
    key = "k" * 32
    good = sec.sign({"exp": time.time() + 60}, key, "session")
    assert sec.unsign(good, key, "session")
    assert not sec.unsign(good, key, "scope"), "a session token must not work as a scope token"
    assert not sec.unsign(good, "x" * 32, "session")
    assert not sec.unsign(good[:-2] + "AA", key, "session")
    assert not sec.unsign(sec.sign({"exp": time.time() - 1}, key, "session"), key, "session")
    for junk in ("", "a", "a.b", "a.b.c", "é.é"):
        assert not sec.unsign(junk, key, "session")


@pytest.mark.parametrize("secret,text", [
    ("AKIAIOSFODNN7EXAMPLE", "key: AKIAIOSFODNN7EXAMPLE"), ("hunter2secret", "password = 'hunter2secret'"), ("s3cretpw", "postgres://user:s3cretpw@db/app"),
    ("abc123def456", "Authorization: Bearer abc123def456"), ("MIIEowIBAAKC", "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKC\n-----END RSA PRIVATE KEY-----"),
])
def test_secrets_are_redacted(secret, text):
    assert secret not in sec.redact(text)


def test_code_is_not_redacted():
    for code in ("const token = jwt.sign(user)", "password = req.body.password", "apiKey: process.env.API_KEY"):
        assert sec.redact(code) == code


def test_startup_refuses_weak_secrets():
    with pytest.raises(RuntimeError, match="ACCESS_TOKEN"):
        Settings(access_token="change-me", signing_key="x" * 40).require_secrets()


# --- The egress proxy, run for real on local sockets -------------------------

@pytest.fixture
def proxy(monkeypatch):
    monkeypatch.setenv("TUTUSEC_SIGNING_KEY", get_settings().signing_key)
    path = Path(__file__).resolve().parents[2] / "scopeproxy/proxy.py"
    spec = importlib.util.spec_from_file_location("scopeproxy", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def through(proxy, request_for, allow=True):
    """Start a target and the proxy, send one raw request, return the reply and what the target saw."""
    async def go():
        seen = []

        async def target(r, w):
            seen.append(await r.readuntil(b"\r\n\r\n"))
            w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nhi")
            await w.drain()
            w.close()
        t = await asyncio.start_server(target, "127.0.0.1", 0)
        p = await asyncio.start_server(proxy.handle, "127.0.0.1", 0)
        port = t.sockets[0].getsockname()[1]
        proxy.PRIVATE_OK = {f"127.0.0.1:{port}"} if allow else set()
        r, w = await asyncio.open_connection("127.0.0.1", p.sockets[0].getsockname()[1])
        w.write(request_for(port))
        await w.drain()
        reply = await asyncio.wait_for(r.read(), 5)
        t.close()
        p.close()
        return reply, seen
    return asyncio.run(go())


def auth(url):
    return b"Proxy-Authorization: Basic " + base64.b64encode(f"scope:{sec.scope_token(url, 60)}".encode())


def test_proxy_allows_only_the_signed_target(proxy):
    reply, seen = through(proxy, lambda p: b"GET http://127.0.0.1:%d/x HTTP/1.1\r\n%s\r\n\r\n" % (p, auth(f"http://127.0.0.1:{p}/")))
    assert reply.endswith(b"hi") and seen[0].startswith(b"GET /x ") and b"roxy-" not in seen[0]


@pytest.mark.parametrize("make,status", [
    (lambda p: b"GET http://127.0.0.1:%d/ HTTP/1.1\r\n\r\n" % p, b"407"),
    (lambda p: b"GET http://127.0.0.1:%d/ HTTP/1.1\r\n%s\r\n\r\n" % (p, auth("http://127.0.0.1:1/")), b"403"),
    (lambda p: b"CONNECT 127.0.0.1:%d HTTP/1.1\r\n%s\r\n\r\n" % (p, auth("http://other.example/")), b"403"),
])
def test_proxy_refuses_everything_else(proxy, make, status):
    reply, seen = through(proxy, make)
    assert status in reply.split(b"\r\n")[0] and not seen


def test_proxy_refuses_private_and_metadata_addresses(proxy):
    reply, seen = through(proxy, lambda p: b"GET http://127.0.0.1:%d/ HTTP/1.1\r\n%s\r\n\r\n" % (p, auth(f"http://127.0.0.1:{p}/")), allow=False)
    assert b"403" in reply and not seen
    proxy.PRIVATE_OK = {"169.254.169.254:80"}
    with pytest.raises(proxy.Refused, match="Link-local"):
        asyncio.run(proxy.resolve("169.254.169.254", 80))


def test_sign_in_details_are_encrypted_at_rest():
    sealed = seal({"login": {"password": "hunter2-hunter2"}})
    assert "hunter2" not in str(sealed)
    assert unseal(sealed)["login"]["password"] == "hunter2-hunter2"
    assert seal({}) is None and unseal(None) == {}
    with pytest.raises(ValueError):
        unseal({"sealed": sealed["sealed"][:-6] + "AAAAAA"})


def test_yaml_alias_bomb_is_refused():
    lines = ["x0: &x0 [a, a]"] + [f"x{i}: &x{i} [{','.join([f'*x{i - 1}'] * 10)}]" for i in range(1, 12)]
    with pytest.raises(yaml.YAMLError):
        safe_yaml.load("\n".join(lines))
    with pytest.raises(yaml.YAMLError):
        safe_yaml.load("a: &a [*a]")
    assert safe_yaml.load("base: &b {x: 1}\nuse: *b") == {"base": {"x": 1}, "use": {"x": 1}}
