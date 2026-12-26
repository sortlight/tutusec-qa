"""One test job per process: python jobs.py job.json result.json"""
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit

HERE = Path(__file__).parent


class JobError(Exception):
    pass


class Results(list):
    def add(self, name, status, detail="", severity=None, remediation="", url=None, help_url=None, shot=None):
        self.append({"name": name[:300], "status": status, "detail": detail[:3000], "severity": severity, "remediation": remediation,
                     "url": url, "help_url": help_url, "screenshot": base64.b64encode(shot).decode() if shot else None})


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"


class Browser:
    """A browser limited to the origin under test. Everything else is blocked and recorded, never reported as a fault."""

    def __init__(self, job):
        from playwright.sync_api import sync_playwright

        self.base, self.blocked = origin(job["url"]), set()
        self.pw = sync_playwright().start()
        proxy = None
        if job.get("proxy"):
            proxy = {"server": job["proxy"], "username": "scope", "password": job["scope"], "bypass": "<-loopback>"}
        self.sandboxed = os.environ.get("CHROMIUM_SANDBOX") == "1"
        opts = {"proxy": proxy, "args": ["--disable-dev-shm-usage"]}
        try:
            self.browser = self.pw.chromium.launch(chromium_sandbox=self.sandboxed, **opts)
        except Exception:
            # Some hosts forbid user namespaces. The container, which has no internet or secrets, is still the boundary.
            self.sandboxed = False
            self.browser = self.pw.chromium.launch(chromium_sandbox=False, **opts)

    def context(self, **kw):
        ctx = self.browser.new_context(accept_downloads=False, service_workers="block", **kw)
        ctx.set_default_timeout(8000)
        ctx.route("**/*", self._route)
        ctx.route_web_socket(re.compile(".*"), lambda ws: None if origin(ws.url.replace("ws", "http", 1)) != self.base else ws.connect_to_server())
        return ctx

    def _route(self, route):
        url = route.request.url
        if origin(url) == self.base or url.startswith(("data:", "blob:")):
            route.continue_()
        else:
            self.blocked.add(origin(url))
            route.abort("blockedbyclient")

    def close(self):
        self.browser.close()
        self.pw.stop()


def canonical(url: str) -> str:
    """/index.html and / are the same page."""
    return re.sub(r"/index\.html?$", "/", url)


def open_page(page, url):
    try:
        res = page.goto(url, wait_until="load", timeout=20000)
        try:
            page.wait_for_load_state("networkidle", timeout=4000)
        except Exception:  # noqa: S110 - pages that poll never go idle
            pass
        return res, None
    except Exception as e:
        return None, re.sub(r"\s+", " ", str(e))[:200]


def crawl_links(page, base):
    hrefs = page.eval_on_selector_all("a[href]", "els => els.slice(0,300).map(e => [e.getAttribute('href'), (e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,60)])")
    inside, fragments, outside = {}, [], 0
    for href, text in hrefs:
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        full, frag = urldefrag(urljoin(page.url, href))
        full = canonical(full)
        if href.startswith("#") or (frag and full == canonical(urldefrag(page.url)[0])):
            fragments.append((frag, text))
        elif origin(full) == base:
            inside.setdefault(full, text)
        else:
            outside += 1
    return inside, fragments, outside


MARK = "() => { window.__t = 0; new MutationObserver(m => { window.__t += m.length }).observe(document, {subtree:true, childList:true, attributes:true, characterData:true}) }"


def functional(job) -> dict:
    out, b = Results(), Browser(job)
    interactive, max_pages = bool(job.get("interactive")), int(job.get("max_pages", 6))
    queue, seen, link_status, tested = [canonical(job["url"])], set(), {}, 0
    try:
        ctx = b.context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        errors, failed, requests = [], [], []
        page.on("pageerror", lambda e: errors.append(str(e)[:300]))
        page.on("console", lambda m: errors.append(m.text[:300]) if m.type == "error" and not re.search(r"net::ERR_|Failed to load resource", m.text) else None)
        page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status >= 400 and r.request.resource_type not in ("document",) else None)
        page.on("request", lambda r: requests.append(r.url))
        page.on("dialog", lambda d: (requests.append("dialog"), d.dismiss()))
        while queue and tested < max_pages:
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            errors.clear()
            failed.clear()
            res, err = open_page(page, url)
            status = res.status if res else 0
            if err or status >= 400:
                if tested == 0:
                    raise JobError(f"The start page could not be opened ({err or f'status {status}'}).")
                out.add("Page loads", "failed", err or f"The server answered with status {status}", "high", "Fix or remove the page, and any links to it.", url, shot=page.screenshot() if res else None)
                continue
            tested += 1
            out.add("Page loads", "passed", f"Status {status}", url=url)
            if errors:
                out.add("Page runs without script errors", "failed", "\n".join(dict.fromkeys(errors)), "medium", "Open the browser console on this page and fix each error.", url, shot=page.screenshot())
            else:
                out.add("Page runs without script errors", "passed", url=url)
            if failed:
                out.add("Images and files load", "failed", "\n".join(dict.fromkeys(failed)), "medium", "Correct the file paths, or add the missing files to the build.", url, shot=page.screenshot())
            else:
                out.add("Images and files load", "passed", url=url)

            links, fragments, outside = crawl_links(page, b.base)
            broken, routed = [], 0
            for link, text in list(links.items())[:60]:
                if link not in link_status:
                    try:
                        # Fetch from inside the page so the request stays under the same scope rules
                        r = page.evaluate("async u => { const r = await fetch(u, {method:'GET'}); return [r.status, r.headers.get('x-tutusec-fallback')] }", link)
                        link_status[link] = tuple(r)
                    except Exception:
                        link_status[link] = (0, None)
                code, fallback = link_status[link]
                routed += bool(fallback)
                if code >= 400 or code == 0:
                    broken.append(f"{text or '(no text)'} → {link} ({code or 'no answer'})")
                elif link not in seen:
                    queue.append(link)
            ids = set(page.evaluate("() => [...document.querySelectorAll('[id],a[name]')].flatMap(e => [e.id, e.getAttribute('name')])"))
            dead = [f"{t or '(no text)'} → #{f}" for f, t in fragments if f not in ids and f not in ("top",) and not f.startswith(("/", "!"))]
            notes = (f"{outside} link(s) to other sites were not checked." if outside else "") + (f" {routed} link(s) are handled by the app's own router." if routed else "")
            if broken:
                out.add("Links work", "failed", "\n".join(broken), "medium", "Point each link to a page that exists, or remove it.", url)
            elif links:
                out.add("Links work", "passed", f"{len(links)} link(s) checked. {notes}".strip(), url=url)
            if dead:
                out.add("In-page links have a destination", "warning", "\n".join(dict.fromkeys(dead)), "low", "Give the link a real destination, or use a button if it triggers an action.", url)

            forms(page, out, url)
            if interactive:
                buttons(page, out, url, errors, requests)

            phone = b.context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            small = phone.new_page()
            r2, _ = open_page(small, url)
            if r2:
                over = small.evaluate("() => { const w = Math.min(390, screen.width); const wide = [...document.body.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > w + 2 && getComputedStyle(e).position !== 'fixed' }); return [document.documentElement.scrollWidth, wide.slice(0,3).map(e => e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + String(e.className).split(' ')[0] : ''))] }")
                has_viewport = small.evaluate("() => !!document.querySelector('meta[name=viewport]')")
                if not has_viewport:
                    out.add("Layout fits a phone screen", "failed", "The page has no viewport setting, so phones show a shrunken desktop layout.", "medium", 'Add <meta name="viewport" content="width=device-width, initial-scale=1"> to the page head.', url, shot=small.screenshot())
                elif over[0] > 392:
                    out.add("Layout fits a phone screen", "failed", f"The page is {over[0]} pixels wide on a 390 pixel screen. Widest elements: {', '.join(over[1])}", "medium", "Replace fixed widths with max-width: 100% and let content wrap.", url, shot=small.screenshot())
                else:
                    out.add("Layout fits a phone screen", "passed", url=url)
            phone.close()
        if job.get("login"):
            login(b, job, out)
        ctx.close()
    finally:
        b.close()
    return {"results": out, "stats": {"pages_tested": tested, "links_checked": len(link_status), "blocked_origins": sorted(b.blocked)[:20], "interactive": interactive, "browser_sandbox": b.sandboxed}}


def forms(page, out, url):
    info = page.evaluate("""() => [...document.forms].slice(0,8).map(f => { const c = [...f.elements].filter(e => /INPUT|SELECT|TEXTAREA/.test(e.tagName) && !['hidden','submit','button','reset','image'].includes(e.type));
      return {name: f.getAttribute('aria-label') || f.id || f.getAttribute('name') || 'unnamed form', n: c.length, search: f.getAttribute('role') === 'search' || c.some(e => e.type === 'search'), req: c.filter(e => e.required || e.getAttribute('aria-required') === 'true').length, valid: f.checkValidity(), novalidate: f.noValidate,
      email: c.filter(e => /e-?mail/i.test(e.name + e.id + e.placeholder) && e.type === 'text').length } })""")
    for f in info:
        if not f["n"] or f["search"]:
            continue
        name = f"Form '{f['name']}' checks its input"
        if f["novalidate"]:
            out.add(name, "skipped", "The form handles checks in script, which this test does not judge.", url=url)
        elif not f["req"]:
            out.add(name, "warning", "No field is marked as required, so the browser lets people submit it empty. A script or the server may still check it.", "low", "Add the required attribute to fields that must be filled in, and check the values on the server too.", url)
        elif f["email"]:
            out.add(name, "warning", "An email field uses a plain text input, so the browser does not check the format.", "low", 'Use <input type="email">.', url)
        else:
            out.add(name, "passed" if not f["valid"] else "warning", f"{f['req']} required field(s). The browser blocks an empty submission." if not f["valid"] else "Required fields are already filled in, so an empty submission was not tested.", None, url=url)


def buttons(page, out, url, errors, requests):
    """Press each visible button once in a fresh copy of the page and watch for errors or a total lack of response."""
    sel = "button:visible:not([type=submit]):not(form button), [role=button]:visible, input[type=button]:visible"
    count = min(page.locator(sel).count(), 15)
    ok = 0
    for i in range(count):
        if open_page(page, url)[1]:
            return
        btn = page.locator(sel).nth(i)
        try:
            if btn.is_disabled():
                continue
            label = (btn.inner_text() or btn.get_attribute("aria-label") or "(no text)").strip().replace("\n", " ")[:60]
            errors.clear()
            page.evaluate(MARK)
            requests.clear()
            btn.click(timeout=3000)
            page.wait_for_timeout(500)
            changed = page.url != url or requests or page.evaluate("() => window.__t === undefined || window.__t > 0")
        except Exception:
            out.add("Button can be pressed", "warning", f"Button {i + 1} could not be pressed. Something may cover it.", "low", "Check that nothing overlaps the button.", url)
            continue
        if errors:
            out.add(f"Button '{label}' works", "failed", "\n".join(dict.fromkeys(errors)), "high", "Fix the script error that the button triggers.", url, shot=page.screenshot())
        elif not changed:
            out.add(f"Button '{label}' works", "failed", "Nothing on the page changed and no request was sent after pressing it.", "medium", "Connect the button to its action, or remove it.", url, shot=page.screenshot())
        else:
            ok += 1
    if ok:
        out.add("Buttons respond", "passed", f"{ok} button(s) responded without errors", url=url)
    open_page(page, url)


def login(b, job, out):
    c = job["login"]
    ctx = b.context(viewport={"width": 1280, "height": 800})
    page = ctx.new_page()
    name = "Sign-in works"
    try:
        _, err = open_page(page, urljoin(job["url"], c.get("path") or "/"))
        if err:
            return out.add(name, "failed", "The sign-in page could not be opened", "high", "Check the sign-in address.", page.url)
        page.fill(c["user_selector"], c["username"])
        page.fill(c["password_selector"], c["password"])
        page.click(c["submit_selector"])
        page.get_by_text(c["success_text"]).first.wait_for(timeout=10000)
        out.add(name, "passed", f"'{c['success_text']}' appeared after signing in", url=page.url)
    except Exception as e:
        kind = "The success text did not appear after signing in" if "get_by_text" in str(e) else "A field or button in the sign-in settings was not found"
        # Blank the fields first so the picture never contains credentials
        page.evaluate("() => document.querySelectorAll('input').forEach(i => { i.value = '' })")
        out.add(name, "failed", kind, "high", "Check the selectors, the test account and the expected text.", page.url, shot=page.screenshot())
    finally:
        ctx.close()


def accessibility(job) -> dict:
    out, b = Results(), Browser(job)
    axe = (HERE / "vendor/axe.min.js").read_text()
    level = {"critical": "high", "serious": "medium", "moderate": "low", "minor": "low"}
    queue, seen, tested, passes, manual = [canonical(job["url"])], set(), 0, 0, 0
    try:
        page = b.context(viewport={"width": 1280, "height": 800}).new_page()
        while queue and tested < int(job.get("max_pages", 6)):
            url = queue.pop(0)
            if url in seen:
                continue
            seen.add(url)
            res, err = open_page(page, url)
            if err or res is None or res.status >= 400:
                if tested == 0 and not queue:
                    raise JobError(f"The start page could not be opened ({err or f'status {res.status}'}).")
                continue
            tested += 1
            page.evaluate(axe + "\n;void 0")
            r = page.evaluate("async () => { const r = await axe.run(document, {runOnly: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}); return {v: r.violations.map(v => ({id: v.id, help: v.help, d: v.description, i: v.impact, u: v.helpUrl, t: v.tags, n: v.nodes.length, nodes: v.nodes.slice(0,4).map(n => [n.target.join(' '), n.html.slice(0,200), n.failureSummary])})), p: r.passes.length, m: r.incomplete.length} }")
            passes += r["p"]
            manual += r["m"]
            for v in r["v"]:
                wcag = any(t.startswith("wcag") for t in v["t"])
                out.add(v["help"], "failed" if wcag else "warning", f"{v['n']} element(s) affected.\n" + "\n".join(f"{t}: {h}" for t, h, _ in v["nodes"]), level.get(v["i"], "low"),
                        re.sub(r"\s*\n\s*", " ", v["nodes"][0][2] or v["d"]), url, v["u"])
            if not r["v"]:
                out.add("No automatically detectable accessibility problems", "passed", f"{r['p']} rules passed on this page", url=url)
            links, _, _ = crawl_links(page, b.base)
            queue += [x for x in links if x not in seen]
    finally:
        b.close()
    return {"results": out, "stats": {"pages_tested": tested, "rules_passed": passes, "needs_manual_check": manual, "browser_sandbox": b.sandboxed}}


def api(job) -> dict:
    spec = Path("spec" + job["spec_ext"])
    spec.write_text(job["spec"])
    cmd = ["schemathesis", "run", str(spec), "--url", job["url"], "--phases", "examples,coverage,fuzzing", "--max-examples", str(int(job.get("max_examples", 20))),
           "--exclude-checks", "unsupported_method", "--generation-deterministic", "--report", "junit,json", "--report-junit-path", "r.xml", "--report-json-path", "r.json",
           "--rate-limit", job.get("rate_limit", "20/s"), "--request-timeout", "10", "--max-redirects", "0", "--continue-on-failure"]
    if job.get("proxy"):
        cmd += ["--proxy", job["proxy"].replace("://", f"://scope:{job['scope']}@")]
    if not job.get("allow_writes"):
        for m in ("POST", "PUT", "PATCH", "DELETE", "TRACE"):
            cmd += ["--exclude-method", m]
    # Header values go through a config file so they never appear in the process list
    env = dict(os.environ)
    if job.get("auth_header"):
        env["ST_AUTH"] = job["auth_header"]
        Path("schemathesis.toml").write_text('headers = { Authorization = "${ST_AUTH}" }\n')
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if p.returncode not in (0, 1) or not Path("r.json").is_file():
        text = re.sub(r"scope:[^@\s]+@", "", (p.stdout + p.stderr)[-800:])
        raise JobError("Schemathesis could not run the specification. " + re.sub(r"\s+", " ", text))
    summary = json.loads(Path("r.json").read_text())
    return {"junit": Path("r.xml").read_text() if Path("r.xml").is_file() else "", "summary": {k: summary.get(k) for k in ("operations", "test_cases", "stop_reason", "failures", "errors")}}


if __name__ == "__main__":
    job = json.loads(Path(sys.argv[1]).read_text())
    Path(sys.argv[1]).unlink()
    try:
        result, code = {"functional": functional, "accessibility": accessibility, "api": api}[job["type"]](job), 0
    except JobError as e:
        result, code = {"error": str(e)}, 3
    Path(sys.argv[2]).write_text(json.dumps(result))
    sys.exit(code)
