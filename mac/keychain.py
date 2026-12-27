"""Keep secrets in the macOS Keychain, never in files or in the project."""
import subprocess

ACCOUNT = "wa-backup"
IPHONE_PASSWORD = "WA Backup iPhone password"
DRIVE_CLIENT_SECRET = "WA Backup Drive app secret"
DRIVE_REFRESH_TOKEN = "WA Backup Drive access"


def read(item: str) -> str:
    found = subprocess.run(["security", "find-generic-password", "-a", ACCOUNT, "-s", item, "-w"],
                           text=True, capture_output=True)
    return found.stdout.rstrip("\n") if found.returncode == 0 else ""


def save(item: str, value: str) -> None:
    # Sent through standard input, so the value never shows up in the list of running programs.
    quoted = value.replace("\\", "\\\\").replace('"', '\\"')
    done = subprocess.run(["security", "-i"], text=True, capture_output=True,
                          input=f'add-generic-password -U -a {ACCOUNT} -s "{item}" -w "{quoted}"\n')
    if done.returncode or read(item) != value:
        raise OSError(f"Could not save “{item}” in the Keychain.")
