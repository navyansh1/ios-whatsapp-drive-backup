"""Back up the connected iPhone into the encrypted archive.

Read-only on the phone: the only thing asked of it is Apple's own "Backup". There is deliberately
no restore, delete or erase code in this project. The one setting that can be changed is the
backup password, and only when the person types one in.

The first run copies everything. Later runs into the same folder are incremental.
"""
import asyncio
import logging
import shutil
import sys
import tempfile
import time
from pathlib import Path

from pymobiledevice3.exceptions import PyMobileDevice3Exception
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.mobilebackup2 import Mobilebackup2Service

import keychain
import settings
from packed_backup import PackedBackupService

FOLDER = "iphone"
MIN_FREE_GB = 60
DEVICE_LOCKED = "MBErrorDomain/208"
PASSWORD_REQUIRED = "MBErrorDomain/207"
MAX_ATTEMPTS = 40            # keeps asking for roughly an hour, then gives up
UNLOCK_WAIT_SECONDS = 90


class PhoneProblem(Exception):
    def __init__(self, text: str, code: str = "phone"):
        super().__init__(text)
        self.code = code


async def connect():
    try:
        return await create_using_usbmux()
    except Exception as error:
        raise PhoneProblem("No iPhone found. Connect it with a cable, unlock it and tap Trust if it asks.") from error


async def back_up(volume: Path, notify) -> None:
    free_gb = shutil.disk_usage(volume).free / 1e9
    if free_gb < MIN_FREE_GB:
        raise PhoneProblem(f"Only {free_gb:.0f} GB is free on the archive disk. {MIN_FREE_GB} GB is needed.", "disk")
    folder = volume / FOLDER
    folder.mkdir(exist_ok=True)
    for _ in range(MAX_ATTEMPTS):
        try:
            return await back_up_once(folder, notify)
        except PyMobileDevice3Exception as error:
            if PASSWORD_REQUIRED in str(error):
                raise PhoneProblem("This iPhone only allows backups that have a password. Set one first.", "password") from error
            if DEVICE_LOCKED not in str(error):
                raise
            notify("The iPhone is locked. Unlock it and enter the passcode.", passcode=True)
            await wait_for_unlock()
    raise PhoneProblem("The iPhone stayed locked, so nothing was copied. Run it again when you are ready.")


async def wait_for_unlock() -> None:
    """Return when the phone reports it is unlocked, or after a while so we ask again anyway."""
    for _ in range(UNLOCK_WAIT_SECONDS // 3):
        await asyncio.sleep(3)
        try:
            if await (await create_using_usbmux()).get_value(key="PasswordProtected") is False:
                return
        except Exception:                # briefly unreachable, for example a cable bump
            continue


async def back_up_once(folder: Path, notify) -> None:
    phone = await connect()
    notify("Enter your passcode on the iPhone when it asks", passcode=True)
    # full=False means: incremental when a finished backup exists, otherwise a full one.
    await PackedBackupService(phone).backup(
        full=False, backup_directory=folder,
        progress_callback=lambda percent: notify("Copying from the iPhone", percent))
    notify("The iPhone backup is complete. You can unplug it.", 100)


async def set_password(password: str) -> None:
    """Protect this iPhone's backups with a password and remember it in the Keychain."""
    if len(password) < 8 or not password.isascii() or not password.isprintable():
        raise PhoneProblem("Please use at least 8 plain letters, numbers or symbols.", "password")
    already_on = await Mobilebackup2Service(await connect()).get_will_encrypt()
    keychain.save(keychain.IPHONE_PASSWORD, password)
    if already_on:                       # the phone keeps its password, the Mac just needs to know it
        return
    with tempfile.TemporaryDirectory() as folder:
        await Mobilebackup2Service(await connect()).change_password(folder, new=password)
    if not await Mobilebackup2Service(await connect()).get_will_encrypt():
        raise PhoneProblem("The iPhone did not accept the password. Please try again.", "password")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    shown = [-1.0]

    def say(text, percent=None, **_):
        if percent is None or percent - shown[0] >= 1 or percent >= 100:
            shown[0] = percent if percent is not None else shown[0]
            print(time.strftime("%H:%M:%S"), text, "" if percent is None else f"{percent:.0f}%", flush=True)

    try:
        asyncio.run(back_up(Path(settings.load()["archive_volume"]), say))
    except PhoneProblem as problem:
        sys.exit(str(problem))
