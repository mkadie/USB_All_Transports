# SPDX-License-Identifier: MPL-2.0
"""Adafruit Fruit Jam as the host: I2C input devices on STEMMA QT become a USB keyboard.

A keyboard report has the same bytes on I2C and on USB, so it is passed on unchanged.
Plug the device into STEMMA QT and the Fruit Jam's USB-C into a computer.
"""

import time

import board
import usb_hid

import usb_all_transports as uat

POLL_SECONDS = 0.01
RESCAN_SECONDS = 1.0

usb_keyboard = None
for d in usb_hid.devices:
    if (d.usage_page, d.usage) == (0x01, 0x06):
        usb_keyboard = d


def to_usb(report):
    if usb_keyboard is None:
        return
    try:
        usb_keyboard.send_report(report)
    except OSError:
        pass                            # no computer is listening


host = uat.Host(uat.I2CHostPort(board.STEMMA_I2C()))
actions = uat.ActionReader()
print("looking for devices at 0x64 to 0x67 ...")
while True:
    keyboards = [d for d in host.scan() if (0x01, 0x06) in d.usages]
    if not keyboards:
        time.sleep(RESCAN_SECONDS)
        continue
    device = keyboards[0]
    print("connected:", device)
    try:
        while True:
            got = device.read()
            if got is None:
                time.sleep(POLL_SECONDS)
                continue
            report = got[1]
            to_usb(report)
            if actions.update(report):
                print("pressed", actions.names(actions.pressed))
    except uat.TransportError as e:     # DeviceLost is one of these
        print("disconnected:", e)
        actions.update(None)
        to_usb(uat.keyboard_report())   # let go of whatever was held
