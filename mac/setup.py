"""Guided setup: everything My Attic needs, one question at a time.

  python setup.py             go through all steps; finished ones are skipped, so it can be repeated
  python setup.py --dry-run   only show what would be done

Everything it makes belongs to you: a free Firebase project without a billing account, an encrypted
archive on your own disk, and one folder in your own Google Drive.
"""
import json
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import settings

HERE = Path(__file__).resolve().parent
DRY = "--dry-run" in sys.argv
SERVICES = ["drive", "firestore", "identitytoolkit", "firebaserules", "firebasehosting"]
REGIONS = {"1": ("Americas", "nam5"), "2": ("Europe", "eur3"), "3": ("Asia", "asia-south1")}
SHARE = HERE / "share"                 # the downloaded app brings the phone app ready-made, so fewer tools are needed
TOOLS = {"gcloud": "brew install --cask gcloud-cli", "firebase": "npm install -g firebase-tools",
         "node": "brew install node", "npm": "brew install node"} if not SHARE.is_dir() else {
    "gcloud": "brew install --cask gcloud-cli", "firebase": "brew install firebase-cli"}


PLACE: list[Path] = []


class Stop(Exception):
    """Something the person has to do first."""


def title(number: int, text: str) -> None:
    print(f"\n\033[1m{number}  {text}\033[0m")


def ask(question: str, default: str = "") -> str:
    if DRY:
        print(f"   ? {question} [{default or 'would ask'}]")
        return default
    return input(f"   {question}{f' [{default}]' if default else ''}: ").strip() or default


def run(*command: str, quiet: bool = True, cwd: Path | None = None) -> str:
    if DRY:
        print("   would run:", " ".join(command))
        return ""
    done = subprocess.run(command, text=True, capture_output=quiet, cwd=cwd)
    if done.returncode:
        problem = ((done.stderr or "") + (done.stdout or "")).strip().splitlines()
        raise Stop(f"This step did not work: {' '.join(command[:3])}\n   " + "\n   ".join(problem[-4:]))
    return done.stdout or ""


def look(*command: str) -> str:
    """Run something that only reads. Never fails."""
    try:
        return subprocess.run(command, text=True, capture_output=True, timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def project_folder() -> Path:
    """Where the source is: next to this file, or remembered by install.sh. From the app, a copy that may be written to."""
    if SHARE.is_dir():
        if not PLACE:
            PLACE.append(Path(tempfile.mkdtemp(prefix="my-attic-setup-")) / "share")
            shutil.copytree(SHARE, PLACE[0])
        return PLACE[0]
    for folder in (HERE.parent, Path(settings.load().get("source", ""))):
        if (folder / "firestore.rules").is_file():
            return folder
    raise Stop("Run this from the project folder: mac/setup.py")


def tools() -> None:
    missing = {fix for tool, fix in TOOLS.items() if not shutil.which(tool)}
    if missing and shutil.which("brew") and not DRY and ask(
            f"{len(missing)} free tools are missing. Install them now with Homebrew? yes or no", "yes").lower().startswith("y"):
        for fix in sorted(missing):
            run(*fix.split(), quiet=False)
        missing = {fix for tool, fix in TOOLS.items() if not shutil.which(tool)}
    if missing:
        raise Stop("A few free tools are missing. Install them, then run this again:\n\n   " + "\n   ".join(sorted(missing))
                   + ("" if shutil.which("brew") else "\n\n   They need Homebrew first: https://brew.sh"))
    print("   All there.")


def owner() -> str:
    account = look("gcloud", "config", "get-value", "account")
    if "@" not in account:
        print("   Google opens in your browser. Sign in with the account that should own the free project.")
        run("gcloud", "auth", "login", quiet=False)
        account = look("gcloud", "config", "get-value", "account")
    if "@" not in look("firebase", "login:list"):
        run("firebase", "login", quiet=False)
    print(f"   Signed in as {account or 'you'}.")
    return account


def firebase_project(account: str) -> str:
    folder, project = project_folder(), settings.load()["firebase_project"]
    if project:
        print(f"   Using {project}.")
    else:
        project = f"my-attic-{secrets.token_hex(4)}"
        run("firebase", "projects:create", project, "--display-name", "My Attic", "--non-interactive")
        if not DRY:
            settings.save(firebase_project=project)
        print(f"   Created {project}. It has no billing account, so it cannot cost anything.")
    run("gcloud", "services", "enable", *(f"{s}.googleapis.com" for s in SERVICES), "--project", project)
    if "WEB" not in look("firebase", "apps:list", "--project", project):
        run("firebase", "apps:create", "WEB", "My Attic", "--project", project, "--non-interactive")
    if not look("gcloud", "firestore", "databases", "list", "--project", project, "--format=value(name)"):
        choice = ask("Where are you? 1 Americas, 2 Europe, 3 Asia", "1")
        run("gcloud", "firestore", "databases", "create", "--location", REGIONS.get(choice, REGIONS["1"])[1],
            "--type=firestore-native", "--project", project)
    run("firebase", "deploy", "--only", "firestore:rules", "--project", project, "--non-interactive", cwd=folder)

    login = folder / "firebase.auth.json"
    config = {"auth": {"providers": {"googleSignIn": {
        "oAuthBrandDisplayName": "My Attic", "supportEmail": account,
        "authorizedRedirectUris": ["http://localhost:8765/", *(f"https://{project}.{end}/__/auth/handler" for end in ("web.app", "firebaseapp.com"))]}}}}
    if not DRY:
        login.write_text(json.dumps(config))
    try:
        run("firebase", "deploy", "--only", "auth", "--config", login.name, "--project", project, "--non-interactive", cwd=folder)
    finally:
        if not DRY:
            login.unlink(missing_ok=True)
    return project


def disk() -> None:
    import wa_backup
    image = settings.load()["disk_image"]
    if image:
        print(f"   Using {image}.")
        return
    print("   An external disk is best. It needs room for your whole iPhone, twice.")
    answer = ask("Drag the disk or a folder into this window and press Return")
    if DRY:
        print("   would create an encrypted archive there, with its password in your Keychain")
        return
    place = Path(re.sub(r"\\(.)", r"\1", answer).strip("'\" "))
    if not answer or not place.is_dir():
        raise Stop("That is not a disk or folder. Run this again when it is connected.")
    print("   Creating the encrypted archive. This can take a minute.")
    print(f"   Ready: {wa_backup.use_disk(place, create=True)}")


def drive() -> None:
    import drive_login
    import keychain
    if settings.load()["drive_account"] and keychain.read(keychain.DRIVE_REFRESH_TOKEN):
        print("   Already connected.")
        return
    account = ask("Which Google account should hold your files? Its address").lower()
    if DRY:
        print("   would open Google's sign-in page and wait for it")
        return
    if "@" not in account:
        raise Stop("That does not look like an email address.")
    settings.save(drive_account=account)
    print("   Your browser opens. Choose that account and tick the Google Drive box.")
    drive_login.main(open_browser=True)


def phone_app(project: str) -> str:
    folder = project_folder()
    if settings.load().get("app_url"):
        print("   Already online. It will be brought up to date.")
        if settings.load().get("vercel_project"):          # published somewhere else, see site/publish.sh
            return settings.load()["app_url"]
    if not SHARE.is_dir():
        run("npm", "ci", "--no-fund", "--no-audit", cwd=folder / "app")
        run("npm", "run", "build", cwd=folder / "app")
    out = folder / "app" / "online"
    if not DRY:
        shutil.rmtree(out, ignore_errors=True)
        shutil.copytree(folder / "app" / "dist", out / "app", ignore=shutil.ignore_patterns("sample"))
    run("firebase", "deploy", "--only", "hosting", "--config", "firebase.hosting.json", "--project", project,
        "--non-interactive", cwd=folder)
    address = f"https://{project}.web.app/app/"
    if not DRY:
        settings.save(app_url=address)
        shutil.rmtree(out, ignore_errors=True)
        try:
            urllib.request.urlopen(address, timeout=30)
        except urllib.error.URLError as error:
            raise Stop(f"The app was sent but does not answer yet ({error}). Try again in a minute.") from error
    return address


def main() -> int:
    print("\nMy Attic setup" + (", dry run: nothing will be changed" if DRY else ""))
    try:
        title(1, "Tools"); tools()                                        # noqa: E702
        title(2, "Your Google account for the free project"); account = owner()          # noqa: E702
        title(3, "A free Firebase project, for signing in"); project = firebase_project(account)  # noqa: E702
        title(4, "Where to keep the archive"); disk()                     # noqa: E702
        title(5, "Google Drive"); drive()                                 # noqa: E702
        title(6, "The app for your phone"); address = phone_app(project)  # noqa: E702
    except Stop as problem:
        print(f"\n{problem}\n\nNothing is lost. Run this again to carry on from here.")
        return 1
    except KeyboardInterrupt:
        print("\n\nStopped. Run this again to carry on from here.")
        return 1
    print(f"""
\033[1mAll set.\033[0m

   1. Open My Attic in your Applications folder, connect your iPhone and press Back up now.
   2. On your iPhone, open {address}
      in Safari, tap Share, then Add to Home Screen. Sign in from there after the first backup.
""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
