import tempfile
import threading
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from great_outdoors.core.net import transport
from great_outdoors.core.net.challenge import cloudflare_challenge

CHALLENGE = b"<html><title>Just a moment...</title><script>window._cf_chl_opt={cType: 'managed'}</script></html>"
REAL = b"<html><div class='br'>campsites</div></html>"


class FakePage:
    def __init__(self, body):
        self.status, self.body = 200, body


class FakeBrowser:
    def __init__(self, pages):
        self.pages, self.calls = list(pages), []

    def fetch(self, url, **kw):
        self.calls.append(kw)
        return FakePage(self.pages.pop(0))


class DownloadTests(unittest.TestCase):
    def serve(self, length):
        class Page(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(length))
                self.end_headers()
                self.wfile.write(b"12345")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.handle_request, daemon=True).start()
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_port}/list.zip"

    def test_a_whole_file_is_saved_beside_the_real_one_and_a_short_one_is_refused(self):
        path = Path(tempfile.mkdtemp()) / "list.zip"
        self.assertEqual(transport.download(self.serve(5), path).read_bytes(), b"12345")
        self.assertFalse(path.exists())
        with self.assertRaises(IOError):
            transport.download(self.serve(9), path)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.real = transport._browser_session
        transport._local.slow_hosts = set()

    def tearDown(self):
        transport._browser_session = self.real

    def use(self, browser):
        transport._browser_session = lambda timeout, profile: browser

    def test_normal_page_skips_the_solver(self):
        b = FakeBrowser([REAL])
        self.use(b)
        self.assertEqual(transport.request("https://x.test", browser=True), (200, REAL))
        self.assertEqual(b.calls, [{"timeout": 60_000, "network_idle": False}])

    def test_cloudflare_page_is_retried_with_the_solver(self):
        b = FakeBrowser([CHALLENGE, REAL])
        self.use(b)
        self.assertEqual(transport.request("https://x.test", browser=True, timeout=30), (200, REAL))
        self.assertEqual(b.calls[1], {"solve_cloudflare": True, "timeout": 60_000, "network_idle": False})

    def cleared_cookies(self, call):
        class Context:
            def __init__(self):
                self.cleared = []

            def clear_cookies(self, name, domain):
                self.cleared.append((name, domain))

        class Page:
            context = Context()

        call["page_setup"](Page)
        return Page.context.cleared

    def test_a_slow_page_leaves_its_pinned_server_before_the_next_one(self):
        b = FakeBrowser([REAL, REAL, REAL])
        self.use(b)
        with unittest.mock.patch.object(transport.time, "monotonic", side_effect=[0, 31, 40, 41, 50, 51]):
            for _ in range(3):
                transport.request("https://parks.test/calendar", browser=True)
        self.assertNotIn("page_setup", b.calls[0])
        self.assertEqual(
            self.cleared_cookies(b.calls[1]),
            [("AWSALB", "parks.test"), ("AWSALBCORS", "parks.test"), ("JSESSIONID", "parks.test")],
        )
        self.assertNotIn("page_setup", b.calls[2])

    def test_a_page_that_never_loads_is_tried_once_more_on_another_server(self):
        class Hangs(FakeBrowser):
            def fetch(self, url, **kw):
                self.calls.append(kw)
                if len(self.calls) == 1:
                    raise TimeoutError("Page.goto: Timeout 60000ms exceeded.")
                return FakePage(REAL)

        b = Hangs([])
        self.use(b)
        self.assertEqual(transport.request("https://parks.test/calendar", browser=True), (200, REAL))
        self.assertNotIn("page_setup", b.calls[0])
        self.assertEqual(len(self.cleared_cookies(b.calls[1])), 3)

    def test_a_page_that_hangs_on_two_servers_is_a_network_error(self):
        class Dead(FakeBrowser):
            def fetch(self, url, **kw):
                self.calls.append(kw)
                raise TimeoutError("Page.goto: Timeout 60000ms exceeded.")

        b = Dead([])
        self.use(b)
        status, body = transport.request("https://parks.test/calendar", browser=True)
        self.assertEqual((status, len(b.calls)), (0, 2))
        self.assertIn(b"Timeout", body)
        transport.request("https://parks.test/calendar", browser=True)
        self.assertEqual(len(b.calls), 3)

    def test_plain_get_and_post(self):
        sent = []

        class Client:
            def get(self, url, **kw):
                sent.append(("GET", kw))
                return FakePage(b"{}")

            def post(self, url, **kw):
                sent.append(("POST", kw))
                return FakePage(b"{}")

        real = transport._plain_session
        transport._plain_session = lambda timeout: Client()
        try:
            transport.request("https://x.test", headers={"Accept": "a"}, timeout=7)
            transport.request("https://x.test", "{}")
            transport.request("https://x.test", b"a=1", headers={"Content-Type": "application/x-www-form-urlencoded"})
            transport.request(
                "https://x.test", {"view": "parkwide", "d": "1/2"}, headers={"Accept": "application/json"}
            )
        finally:
            transport._plain_session = real
        self.assertEqual(sent[0], ("GET", {"headers": {"Accept": "a"}, "timeout": 7}))
        self.assertEqual(sent[1][1]["data"], b"{}")
        self.assertEqual(sent[1][1]["headers"]["Content-Type"], "application/json")
        self.assertEqual(sent[2][1]["headers"]["Content-Type"], "application/x-www-form-urlencoded")
        self.assertEqual(sent[3][1]["data"], b"view=parkwide&d=1%2F2")
        self.assertEqual(sent[3][1]["headers"]["Content-Type"], "application/x-www-form-urlencoded")

    def test_plain_request_is_chrome_on_a_mac(self):
        seen = []

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append({k.lower(): v for k, v in self.headers.items()})
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            self.assertEqual(transport.request(url), (200, b"ok"))
        finally:
            transport.close()
            server.shutdown()
            server.server_close()
        self.assertIn("Chrome/", seen[0]["user-agent"])
        self.assertIn("Macintosh", seen[0]["user-agent"])
        self.assertEqual(seen[0]["sec-ch-ua-platform"], '"macOS"')

    def test_network_error_is_status_zero(self):
        class Broken:
            def get(self, url, **kw):
                raise ConnectionError("reset")

        real = transport._plain_session
        transport._plain_session = lambda timeout: Broken()
        try:
            self.assertEqual(transport.request("https://x.test"), (0, b"reset"))
        finally:
            transport._plain_session = real

    def test_browse_returns_what_the_page_script_returns(self):
        class Tab:
            def fetch(self, url, page_action, timeout):
                page_action("the page")
                return FakePage(b"")

        self.use(Tab())
        self.assertEqual(transport.browse("https://x.test", lambda page: page.upper()), "THE PAGE")

    def test_browse_raises_what_the_page_script_raised(self):
        class Tab:
            def fetch(self, url, page_action, timeout):
                page_action("the page")
                return FakePage(b"")

        def fail(page):
            raise LookupError("no table")

        self.use(Tab())
        with self.assertRaises(LookupError):
            transport.browse("https://x.test", fail)

    def test_browse_fails_when_the_page_never_opened(self):
        class Tab:
            def fetch(self, url, page_action, timeout):
                return FakePage(b"")

        self.use(Tab())
        with self.assertRaises(IOError):
            transport.browse("https://x.test", lambda page: 1)

    def test_submit_form_posts_each_field_set_in_one_visit(self):
        posted = []

        class Page:
            def wait_for_selector(self, selector, state, timeout):
                posted.append(selector)

            def evaluate(self, script, arg):
                posted.append(arg)
                return 200, f"grid from {arg[1]['from']}"

        class Tab:
            def fetch(self, url, page_action, timeout):
                page_action(Page())
                return FakePage(b"")

        self.use(Tab())
        got = transport.submit_form("https://x.test/camping/", "resForm", [{"from": "a"}, {"from": "b"}])
        self.assertEqual(got, [(200, b"grid from a"), (200, b"grid from b")])
        self.assertEqual(posted[0], "#resForm")
        self.assertEqual([a[0] for a in posted[1:]], ["resForm", "resForm"])

    def test_submit_form_stops_at_the_first_failure(self):
        class Page:
            def evaluate(self, script, arg):
                return 404, "no form #resForm"

        class Tab:
            def fetch(self, url, page_action, timeout):
                page_action(Page())
                return FakePage(b"")

        self.use(Tab())
        self.assertEqual(transport.submit_form("https://x.test", "resForm", [{}, {}]), [(404, b"no form #resForm")])

    def test_browser_post_is_refused(self):
        with self.assertRaises(ValueError):
            transport.request("https://x.test", "{}", browser=True)

    def test_close_survives_a_failing_session(self):
        class Bad:
            def close(self):
                raise RuntimeError("other thread")

        transport._remember("browser", Bad())
        transport.close()

    def test_detect(self):
        self.assertTrue(cloudflare_challenge(CHALLENGE.decode()))
        self.assertTrue(cloudflare_challenge('<script src="https://challenges.cloudflare.com/turnstile/v0/api.js">'))
        self.assertFalse(cloudflare_challenge(REAL.decode()))


if __name__ == "__main__":
    unittest.main()
