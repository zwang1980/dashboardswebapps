"""Download a file, trying again when a site is busy."""
import time
import urllib.request

HEADERS = {"User-Agent": "dashboard-refresh/1.0", "Accept": "*/*"}


class Redirects(urllib.request.HTTPRedirectHandler):
    """The open data portal sends downloads on to "s3.amazonaws.com:443". The signature on that link is for the name
    without the port, which curl and browsers leave out and Python does not."""

    def redirect_request(self, request, fp, code, msg, headers, url):
        return super().redirect_request(request, fp, code, msg, headers, url.replace(".com:443/", ".com/"))


OPENER = urllib.request.build_opener(Redirects)


def fetch(url, body=None, tries=3):
    headers = HEADERS | ({"Content-Type": "application/json"} if body else {})
    for attempt in range(1, tries + 1):
        try:
            with OPENER.open(urllib.request.Request(url, body, headers), timeout=90) as response:
                return response.read()
        except OSError:
            if attempt == tries:
                raise
            time.sleep(5 * attempt)
