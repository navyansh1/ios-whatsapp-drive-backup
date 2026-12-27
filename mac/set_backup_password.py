"""Turn on password-protected backups for the connected iPhone.

You type the password here yourself. It is sent only to your iPhone and saved in this Mac's
Keychain, so later backups can be read without asking again. It is never printed or logged.
"""
import asyncio
import getpass
import sys
import tempfile

from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.mobilebackup2 import Mobilebackup2Service

import keychain

async def main():
    phone = await create_using_usbmux()
    service = Mobilebackup2Service(phone)
    already_on = await service.get_will_encrypt()
    if already_on:
        print("This iPhone already has a backup password. Enter that same password.")
    else:
        print("Choose a password for backups of this iPhone. Write it down somewhere safe:")
        print("without it, encrypted backups of this phone cannot be opened by anyone.")
    password = getpass.getpass("Backup password (nothing appears while you type): ")
    if len(password) < 8 or not password.isascii() or not password.isprintable():
        sys.exit("Please use at least 8 plain letters, numbers or symbols. Nothing was changed.")
    if not already_on and getpass.getpass("Type it once more: ") != password:
        sys.exit("The two did not match. Nothing was changed.")
    keychain.save(keychain.IPHONE_PASSWORD, password)
    if not already_on:
        print("Now unlock the iPhone and enter its passcode there when it asks.")
        with tempfile.TemporaryDirectory() as folder:
            await service.change_password(folder, new=password)
        if not await Mobilebackup2Service(await create_using_usbmux()).get_will_encrypt():
            sys.exit("The iPhone did not turn on password protection. Please run this again.")
    print("Done. Backups of this iPhone are now password-protected.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
    except Exception as error:
        sys.exit(f"Could not finish: {error}")
