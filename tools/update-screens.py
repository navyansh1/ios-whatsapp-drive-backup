"""Sends small fixes of the iPhone app's screens to people who already have the app, without a new version in the App Store.

    iphone/build-web.sh && mac/.venv/bin/python tools/update-screens.py && site/publish.sh

Only for fixes to screens that Apple has reviewed: never for a new purpose, and never when Bridge.swift changed (then raise
Updates.shell and send a new version to the App Store). The signing key stays in this Mac's Keychain. Without it, no app accepts an update.
"""
import base64
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "mac"))
import keychain  # noqa: E402

ITEM = "My Attic screen updates"
SWIFT = HERE / "iphone/ios/MyAttic/Updates.swift"


def maker() -> Ed25519PrivateKey:
    held = keychain.read(ITEM)
    if held:
        return Ed25519PrivateKey.from_private_bytes(base64.b64decode(held))
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    keychain.save(ITEM, base64.b64encode(raw).decode())
    return key


def public(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def make(web: Path, out: Path, key: Ed25519PrivateKey) -> dict:
    """Writes current.json, the signed list, and each file under the name of its fingerprint."""
    shell = int(re.search(r"static let shell = (\d+)", SWIFT.read_text())[1])
    files = {p.relative_to(web).as_posix(): p for p in sorted(web.rglob("*")) if p.is_file() and not p.name.startswith(".") and p.relative_to(web).parts[0] != "sample"}
    odd = [name for name in files if not re.fullmatch(r"[A-Za-z0-9._/-]+", name)]
    assert not odd, f"The app would refuse these names: {odd}"
    shutil.rmtree(out, ignore_errors=True)
    (out / "files").mkdir(parents=True)
    prints = {}
    for name, path in files.items():
        prints[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        shutil.copyfile(path, out / "files" / prints[name])
    edition = {"number": json.loads((web / "edition.json").read_text())["number"], "shell": shell, "files": prints}
    body = json.dumps(edition, separators=(",", ":"), sort_keys=True).encode()
    (out / "current.json").write_text(json.dumps({"edition": base64.b64encode(body).decode(), "signature": base64.b64encode(key.sign(body)).decode()}))
    return edition


if __name__ == "__main__":
    key = maker()
    if sys.argv[1:] == ["key"]:
        print(public(key))
    else:
        assert public(key) in SWIFT.read_text(), "The key in this Mac's Keychain is not the one the app knows"
        done = make(HERE / "iphone/ios/web", HERE / "out/screens", key)
        print(f"Edition {done['number']} for apps with shell {done['shell']}: {len(done['files'])} files in out/screens. site/publish.sh puts them online.")
