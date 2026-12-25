# SPDX-License-Identifier: MPL-2.0
"""Bench, device side: answers every LED report with a key report that carries its value.

Put this on one board and bench_host.py on another, joined by SDA, SCL and GND. On
CircuitPython save it as code.py; on MicroPython as main.py.
"""

import usb_all_transports as uat


def step(device, seconds=0):
    device.poll(seconds)
    value = device.get_last_received_report()
    if value is not None:
        device.send_report(uat.keyboard_report(modifiers=value[0]))


def main():
    try:
        import board
        port = uat.I2CDevicePort(scl=board.SCL, sda=board.SDA)
    except ImportError:
        from machine import Pin
        port = uat.I2CDevicePort(scl=Pin(5), sda=Pin(4), i2c_id=0)
    device = uat.enable(uat.KEYBOARD, port)
    print("bench device at I2C 0x{:02x}".format(port.address))
    while True:
        step(device)


if __name__ == "__main__":
    main()
