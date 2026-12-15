import atexit
import threading
from urllib.parse import urlencode

from great_outdoors.core import config
from great_outdoors.core.net.challenge import cloudflare_challenge
from great_outdoors.core.net.pace import OutOfTime, wait

_local = threading.local()
_open = []
_open_lock = threading.Lock()
SUBMIT = """async ([formId, fields]) => {
  const form = document.getElementById(formId);
  if (!form) return [404, "no form #" + formId + " on " + location.href];
  const data = new FormData(form);
  for (const [name, value] of Object.entries(fields)) data.set(name, value);
  const r = await fetch(form.action || location.href, {method: "POST", body: new URLSearchParams(data)});
  return [r.status, await r.text()];
}"""


def _remember(kind, session):
    with _open_lock:
        _open.append((kind, session))
    return session


def _plain_session(timeout):
    if getattr(_local, "plain", None) is None:
        from scrapling.fetchers import FetcherSession

        manager = FetcherSession(impersonate="chrome", stealthy_headers=True, retries=1, timeout=timeout)
        client = manager.__enter__()
        _remember("plain", manager)
        _local.plain = client
    return _local.plain


def _browser_session(timeout, profile):
    current = getattr(_local, "browser", None)
    if current and current[0] != profile:
        _forget(current[1])
        current = None
    if current is None:
        from scrapling.fetchers import StealthySession

        folder = config.CHROME_PROFILES / profile
        folder.mkdir(parents=True, exist_ok=True)
        session = StealthySession(
            headless=False, real_chrome=True, user_data_dir=str(folder), timeout=timeout * 1000, retries=1
        )
        session.start()
        _remember("browser", session)
        current = _local.browser = (profile, session)
    return current[1]


def _forget(session):
    with _open_lock:
        _open[:] = [(k, s) for k, s in _open if s is not session]
    try:
        session.close()
    except Exception:
        pass
    _local.browser = None


def request(url, body=None, headers=None, timeout=60, browser=False, wait_idle=False, profile="default"):
    if browser and body is not None:
        raise ValueError("browser mode is GET only")
    try:
        if browser:
            fetch_kw = {"timeout": timeout * 1000, "network_idle": wait_idle}
            if headers:
                fetch_kw["extra_headers"] = headers
            page = _browser_session(timeout, profile).fetch(url, **fetch_kw)
            if cloudflare_challenge(page.body[:20000].decode("utf-8", "replace")):
                page = _browser_session(timeout, profile).fetch(
                    url, **{**fetch_kw, "solve_cloudflare": True, "timeout": max(timeout, 60) * 1000}
                )
        elif body is None:
            page = _plain_session(timeout).get(url, headers=headers or {}, timeout=timeout)
        else:
            form = isinstance(body, (dict, list))
            data = urlencode(body) if form else body
            sent = {"Content-Type": "application/json", **(headers or {})}
            if form:
                sent["Content-Type"] = "application/x-www-form-urlencoded"
            page = _plain_session(timeout).post(
                url, data=data.encode("utf-8") if isinstance(data, str) else data, timeout=timeout, headers=sent
            )
        return page.status, page.body
    except (ImportError, TypeError, AttributeError):
        raise
    except Exception as e:
        return 0, str(e).encode("utf-8")


def browse(url, action, profile="default", timeout=60):
    outcome = {}

    def run(page):
        try:
            outcome["value"] = action(page)
        except BaseException as e:
            outcome["error"] = e
        return page

    _browser_session(timeout, profile).fetch(url, page_action=run, timeout=timeout * 1000)
    if "error" in outcome:
        raise outcome["error"]
    if "value" not in outcome:
        raise IOError(f"{url} never opened in Chrome")
    return outcome["value"]


def submit_form(url, form_id, field_sets, profile="default", timeout=60, delay=None):
    def run(page):
        try:
            page.wait_for_selector(f"#{form_id}", state="attached", timeout=timeout * 1000)
        except Exception:
            pass
        out = []
        for i, fields in enumerate(field_sets):
            if i and delay and wait(delay) is None:
                raise OutOfTime(url)
            status, text = page.evaluate(SUBMIT, [form_id, fields])
            out.append((status, text.encode("utf-8")))
            if status != 200:
                break
        return out

    try:
        return browse(url, run, profile, timeout)
    except (ImportError, TypeError, AttributeError):
        raise
    except Exception as e:
        return [(0, str(e).encode("utf-8"))]


def close():
    with _open_lock:
        sessions, _open[:] = list(_open), []
    for kind, session in sessions:
        try:
            session.__exit__(None, None, None) if kind == "plain" else session.close()
        except Exception:
            pass
    _local.__dict__.clear()


atexit.register(close)
