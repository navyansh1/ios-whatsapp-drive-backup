"""Read-only facts about the connected iPhone. Changes nothing on the device.

Usage: phone_facts.py storage|encryption|whatsapp   (each stops itself after 50 seconds)
"""
import asyncio
import inspect
import sys

from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.services.installation_proxy import InstallationProxyService
from pymobiledevice3.services.mobilebackup2 import Mobilebackup2Service

WHATSAPP = ["net.whatsapp.WhatsApp", "net.whatsapp.WhatsAppSMB"]


async def maybe(value):
    return await value if inspect.isawaitable(value) else value


async def storage(lockdown):
    for key in ("TotalDataCapacity", "TotalDataAvailable"):
        size = await maybe(lockdown.get_value("com.apple.disk_usage", key))
        print(f"{key}: {size / 1e9:.1f} GB")


async def encryption(lockdown):
    print("backup encryption on:", await maybe(Mobilebackup2Service(lockdown).get_will_encrypt()))


async def whatsapp(lockdown):
    found = await maybe(InstallationProxyService(lockdown).lookup({
        "BundleIDs": WHATSAPP,
        "ReturnAttributes": ["CFBundleIdentifier", "CFBundleShortVersionString",
                             "StaticDiskUsage", "DynamicDiskUsage"],
    }))
    for bundle, app in (found or {}).items():
        print(bundle, app.get("CFBundleShortVersionString"),
              f"app {app.get('StaticDiskUsage', 0) / 1e9:.2f} GB",
              f"data {app.get('DynamicDiskUsage', 0) / 1e9:.2f} GB")


async def main(name):
    lockdown = await maybe(create_using_usbmux())
    await {"storage": storage, "encryption": encryption, "whatsapp": whatsapp}[name](lockdown)


if __name__ == "__main__":
    check = sys.argv[1]
    try:
        asyncio.run(asyncio.wait_for(main(check), timeout=50))
    except Exception as error:
        print(f"{check} check failed: {type(error).__name__} {error}")
