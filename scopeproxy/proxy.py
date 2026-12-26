"""Scope-enforcing egress proxy. Standard library only.

The browser runner, Schemathesis and ZAP have no route to the internet except through this proxy. Each request must
carry a signed credential naming one host and port, issued by the worker after the owner proved control of the target.
The proxy resolves the name itself, refuses non-public addresses, and connects to the address it checked, so neither a
redirect, a page script nor DNS rebinding can move a scan off target.
"""
import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import socket
import time
from urllib.parse import urlsplit

KEY = os.environ.get("TUTUSEC_SIGNING_KEY", "")
PRIVATE_OK = {t.strip().lower() for t in os.environ.get("TUTUSEC_ALLOWED_PRIVATE_TARGETS", "").split(",") if t.strip()}
PORT = int(os.environ.get("PORT", "3128"))
MAX_HEADER = 64 * 1024
IDLE = 60
SLOTS = asyncio.Semaphore(200)


class Refused(Exception):
    def __init__(self, status: str, message: str):
        self.status, self.message = status, message


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def verify(token: str) -> dict | None:
    try:
        body, mac = token.split(".")
        good = hmac.new(KEY.encode(), f"scope.{body}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(good, _unb64(mac)):
            return None
        data = json.loads(_unb64(body))
        return data if data["exp"] > time.time() else None
    except (ValueError, KeyError, TypeError):
        return None


def is_public(ip: str) -> bool:
    a = ipaddress.ip_address(ip.split("%")[0])
    m = getattr(a, "ipv4_mapped", None) or getattr(a, "sixtofour", None)
    if m:
        a = m
    if a.version == 6 and a in ipaddress.ip_network("64:ff9b::/96"):
        a = ipaddress.ip_address(int(a) & 0xFFFFFFFF)
    return a.is_global and not a.is_multicast and not a.is_reserved


def authorise(headers: dict[str, str], host: str, port: int) -> None:
    scheme, _, cred = headers.get("proxy-authorization", "").partition(" ")
    scope = None
    if scheme.lower() == "basic":
        try:
            scope = verify(base64.b64decode(cred).decode().partition(":")[2])
        except ValueError:
            scope = None
    if not scope:
        raise Refused("407 Proxy Authentication Required", "A valid scope credential is required")
    if (host, port) != (scope["host"], scope["port"]):
        raise Refused("403 Forbidden", "Outside the authorised scope")


async def resolve(host: str, port: int) -> str:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise Refused("502 Bad Gateway", "Host not found") from e
    ips = list(dict.fromkeys(i[4][0] for i in infos))
    if any(ipaddress.ip_address(ip.split("%")[0]).is_link_local for ip in ips):
        raise Refused("403 Forbidden", "Link-local addresses are never allowed")
    if f"{host}:{port}" not in PRIVATE_OK and not all(is_public(ip) for ip in ips):
        raise Refused("403 Forbidden", "The host resolves to a private address")
    return ips[0]


async def pump(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
    try:
        while data := await asyncio.wait_for(src.read(65536), IDLE):
            dst.write(data)
            await dst.drain()
    except (OSError, TimeoutError):
        pass
    finally:
        try:
            dst.close()
        except OSError:
            pass


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    async with SLOTS:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 15)
            lines = head.decode("latin-1").split("\r\n")
            method, target, version = lines[0].split(" ", 2)
            pairs = [ln.partition(":") for ln in lines[1:] if ln]
            headers = {k.strip().lower(): v.strip() for k, _, v in pairs}
            if method == "CONNECT":
                u = urlsplit("//" + target)
            else:
                u = urlsplit(target)
                if u.scheme != "http":
                    raise Refused("400 Bad Request", "Absolute http address or CONNECT expected")
            host, port = (u.hostname or "").lower().rstrip("."), u.port or 80
            authorise(headers, host, port)
            ip = await resolve(host, port)
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(ip, port), 15)
            if method == "CONNECT":
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            else:
                # One request per connection, so a second request cannot slip past the scope check.
                drop = {"proxy-authorization", "proxy-connection", "connection", "keep-alive", "host", "upgrade"}
                path = (u.path or "/") + (f"?{u.query}" if u.query else "")
                out = [f"{method} {path} {version}", f"Host: {u.netloc}"]
                out += [f"{k.strip()}: {v.strip()}" for k, _, v in pairs if k.strip().lower() not in drop]
                up_w.write(("\r\n".join([*out, "Connection: close"]) + "\r\n\r\n").encode("latin-1"))
            await asyncio.gather(pump(reader, up_w), pump(up_r, writer))
        except Refused as e:
            auth = 'Proxy-Authenticate: Basic realm="scope"\r\n' if e.status.startswith("407") else ""
            writer.write(f"HTTP/1.1 {e.status}\r\n{auth}X-Tutusec-Scope: blocked\r\nContent-Length: {len(e.message)}\r\nConnection: close\r\n\r\n{e.message}".encode())
        except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
            try:
                writer.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
        finally:
            try:
                await writer.drain()
                writer.close()
            except OSError:
                pass


async def main() -> None:
    if len(KEY) < 24:
        raise SystemExit("TUTUSEC_SIGNING_KEY is required")
    server = await asyncio.start_server(handle, "0.0.0.0", PORT, limit=MAX_HEADER)  # noqa: S104 - container-internal network only
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
