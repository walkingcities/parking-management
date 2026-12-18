"""Run the release image offline on a disposable disk, simulating a trusted HTTPS proxy."""

import http.client
import os
import re
import secrets
import subprocess
import sys
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

DOMAIN = "parking.example.org"
ORIGIN = "https://" + DOMAIN


def exercise():
    assert os.getuid() == 10001 and os.environ["RENDER_EXTERNAL_URL"] == ORIGIN
    assert os.environ["DATA_DIR"] == "/var/lib/parking"
    cookies = {}

    def visit(path, *, secure=True, data=None):
        client = http.client.HTTPConnection("127.0.0.1", 8000, timeout=4)
        headers = {
            "Host": DOMAIN,
            "X-Forwarded-Proto": "https" if secure else "http",
            "Cookie": "; ".join(k + "=" + v for k, v in cookies.items()),
        }
        if data is not None:
            headers.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": ORIGIN})
        client.request(
            "GET" if data is None else "POST",
            path,
            body=urlencode(data) if data is not None else None,
            headers=headers,
        )
        response = client.getresponse()
        content = response.read()
        for k, v in response.getheaders():
            if k.lower() == "set-cookie":
                for name, morsel in SimpleCookie(v).items():
                    assert morsel["secure"] and morsel["httponly"]
                    cookies[name] = morsel.value
        client.close()
        return response, content

    for _ in range(100):
        try:
            health, _ = visit("/healthz/", secure=False)
            if health.status == 200:
                break
        except OSError:
            pass
        time.sleep(0.2)
    else:
        raise RuntimeError("No healthy response from release image")
    response, _ = visit("/", secure=False)
    assert response.status == 301 and response.getheader("Location") == ORIGIN + "/"
    response, start = visit("/")
    assert response.status == 200 and b"Try a demo" not in start and b"Set up a property" in start
    assert b"no-store" in response.getheader("Cache-Control").encode()
    assert "max-age=" in response.getheader("Strict-Transport-Security")
    for uri in ("/static/style.css", "/static/app.js", "/static/art/courtyard.svg"):
        static, asset = visit(uri)
        assert static.status == 200 and len(asset) > 500
    _, claim = visit("/start/")
    csrf = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', claim).group(1).decode()
    assert "csrftoken" in cookies
    response, _ = visit(
        "/start/",
        data={
            "csrfmiddlewaretoken": csrf,
            "setup": os.environ["SETUP_CODE"],
            "email": "synthetic@example.org",
            "password": secrets.token_urlsafe(31),
            "name": "Test Manager",
        },
    )
    assert response.status == 302 and response.getheader("Location") == "/setup/1/"
    assert "sessionid" in cookies
    response, step = visit("/setup/1/")
    assert response.status == 200 and b"Tell us about your property" in step
    print(
        "Proxy, HTTPS redirects, secure cookies, static assets, demo setting and initial claim passed."
    )


def run():
    image = subprocess.check_output(
        ["docker", "compose", "images", "-q", "parking"], text=True
    ).strip()
    if not image or "\n" in image:
        raise RuntimeError("Start exactly one local Compose service before the image check.")
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--network",
            "none",
            "--tmpfs",
            "/var/lib/parking",
            "--env",
            "RENDER_EXTERNAL_URL=" + ORIGIN,
            "--env",
            "SETUP_CODE",
            image,
        ],
        env={**os.environ, "SETUP_CODE": secrets.token_urlsafe(40)},
        text=True,
    ).strip()
    try:
        subprocess.run(
            ["docker", "exec", "-i", "--user", "10001", container, "python", "-", "isolated"],
            input=Path(__file__).read_bytes(),
            check=True,
        )
    finally:
        subprocess.run(
            ["docker", "stop", "--time", "3", container], check=True, stdout=subprocess.DEVNULL
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["isolated"]:
        exercise()
    else:
        run()
