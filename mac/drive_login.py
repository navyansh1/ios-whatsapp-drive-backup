"""Connect the archive to Google Drive, once.

Prints a sign-in link to open in a browser on this Mac, then waits for Google to send the
browser back here. The app only asks to see files it creates itself, plus the account's address
to make sure the right account was picked. The resulting key is stored in the Keychain.
"""
import base64
import hashlib
import json
import secrets
import subprocess
import sys
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import keychain
import settings

REDIRECT = "http://localhost:8765/"
SCOPES = "openid email https://www.googleapis.com/auth/drive.file"
WAIT_SECONDS = 3 * 60 * 60


def post(url: str, form: dict) -> dict:
    with urllib.request.urlopen(url, urllib.parse.urlencode(form).encode(), timeout=30) as response:
        return json.load(response)


def app_client() -> tuple[str, str]:
    """The sign-in client that Firebase made for this project, read with the owner's gcloud login."""
    own = settings.load().get("drive_app", "")
    if own:                              # signed in from the app's window; such a client has no secret
        return own, ""
    saved = settings.load().get("drive_client_id", "")
    secret = keychain.read(keychain.DRIVE_CLIENT_SECRET)
    if saved and secret:
        return saved, secret
    project = settings.load()["firebase_project"]
    owner = subprocess.run(["gcloud", "auth", "print-access-token"], text=True, capture_output=True, check=True)
    request = urllib.request.Request(
        f"https://identitytoolkit.googleapis.com/admin/v2/projects/{project}/defaultSupportedIdpConfigs/google.com",
        headers={"Authorization": f"Bearer {owner.stdout.strip()}", "X-Goog-User-Project": project})
    with urllib.request.urlopen(request, timeout=30) as response:
        config = json.load(response)
    settings.save(drive_client_id=config["clientId"])
    keychain.save(keychain.DRIVE_CLIENT_SECRET, config["clientSecret"])
    return config["clientId"], config["clientSecret"]


def access_token() -> str:
    """A fresh one-hour pass for Drive."""
    client_id, secret = app_client()
    return post("https://oauth2.googleapis.com/token", {
        "client_id": client_id, **({"client_secret": secret} if secret else {}), "grant_type": "refresh_token",
        "refresh_token": keychain.read(keychain.DRIVE_REFRESH_TOKEN)})["access_token"]


def finish(code: str, verifier: str) -> str:
    """Trade the one-time code for a lasting key. Returns a problem to show, or an empty string."""
    client_id, secret = app_client()
    answer = post("https://oauth2.googleapis.com/token", {
        "client_id": client_id, "client_secret": secret, "code": code, "code_verifier": verifier,
        "grant_type": "authorization_code", "redirect_uri": REDIRECT})
    body = answer["id_token"].split(".")[1]
    who = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    wanted = settings.load()["drive_account"].lower()
    if wanted and who.get("email", "").lower() != wanted:
        return "That was a different Google account. Open the link again and choose the account for the archive."
    if "drive.file" not in answer.get("scope", ""):
        return "The Google Drive box was not ticked. Open the link again and allow it."
    if "refresh_token" not in answer:
        return "Google did not send a lasting key. Open the link again."
    if "refresh_token_expires_in" in answer:        # only sent while the project's sign-in is in testing
        return ("Google would end this access after a week, because the project is still in testing. Open "
                "console.cloud.google.com/auth/audience, press Publish app, then run the setup again.")
    keychain.save(keychain.DRIVE_REFRESH_TOKEN, answer["refresh_token"])
    return ""


def finish_in_app(answer: dict) -> str:
    """Complete a sign-in that the Mac app started in its own window. Returns a problem to show, or an empty string."""
    got = post("https://oauth2.googleapis.com/token", {
        "client_id": answer["client"], "code": answer["code"], "code_verifier": answer["verifier"],
        "grant_type": "authorization_code", "redirect_uri": answer["redirect"]})
    if "drive.file" not in got.get("scope", ""):
        return "Please tick the Google Drive box, so My Attic can save your files there."
    if "refresh_token" not in got or "refresh_token_expires_in" in got:
        return "Google Drive could not be connected. Please try again."
    body = got["id_token"].split(".")[1]
    who = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    known = settings.load()
    keychain.save(keychain.DRIVE_REFRESH_TOKEN, got["refresh_token"])
    if known["drive_account"].lower() != who["email"].lower() or known.get("drive_app") != answer["client"]:
        # Folders made with another account or project cannot be seen from here, so new ones are made.
        settings.save(drive_folders=None, drive_package={})
    settings.save(drive_account=who["email"], drive_app=answer["client"])
    return ""


def main(open_browser: bool = False):
    client_id, _ = app_client()
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    connected = False

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            nonlocal connected
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if "code" not in query and "error" not in query:
                self.send_error(404)
                return
            if not secrets.compare_digest(query.get("state", ""), state):
                text = "This link is no longer current. Please use the newest one."
            elif "error" in query:
                text = "Drive was not connected. You can open the link again."
            else:
                try:
                    text = finish(query["code"], verifier)
                except Exception as error:
                    text = f"Google did not accept the sign-in ({type(error).__name__}). Open the link again."
                connected = not text
            message = text or "Google Drive is connected. You can close this page."
            print(message, flush=True)
            page = f"<!doctype html><meta charset=utf-8><title>My Attic</title><body style='font:20px -apple-system;margin:15vh auto;max-width:32em;text-align:center'>{message}"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode())

        def log_message(self, *_):
            pass                         # the address holds a one-time code; keep it out of logs

    server = HTTPServer(("localhost", 8765), Handler)
    server.timeout = WAIT_SECONDS
    server.handle_timeout = lambda: sys.exit("Nobody signed in, so the link was closed. Run this again for a new one.")
    link = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print(link, flush=True)
    if open_browser:
        subprocess.run(["open", link])
    while not connected:
        server.handle_request()


if __name__ == "__main__":
    main()
