# SPDX-License-Identifier: MPL-2.0
"""How long HID over I2C occupies the bus, by counting clock cycles.

Counts 9 clocks per byte (8 bits and an acknowledge), one address byte per start, and one
clock each for a start, a repeated start and a stop. Clock stretching and the gaps a
controller leaves between bytes are not in it, so real transfers are slower. The
transactions come from the library itself, running on its simulated bus.

    python tools/bus_time.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import usb_all_transports as uat
from usb_all_transports.simulated_i2c import SimulatedI2C


def clocks(entries):
    """``entries``: (kind, byte count) of transfers joined by repeated starts."""
    return sum(1 + 9 * (1 + count) for _, count in entries) + 1


def table():
    rows = [("OIR core report, 8-byte read (for comparison)", clocks([("R", 8)]))]
    for name, hid in (("keyboard", uat.KEYBOARD), ("mouse", uat.MOUSE)):
        bus = SimulatedI2C()
        device = uat.enable(hid, bus.device_port())
        port = uat.I2CHostPort(bus, addresses=(0x64,))
        remote, = uat.Host(port).scan()
        d = len(hid.report_descriptor)
        # descriptor; power on; reset; sentinel; report descriptor
        rows.append(("{}: start-up, {}-byte report descriptor".format(name, d),
                     clocks([("W", 2), ("R", 30)]) + clocks([("W", 4)]) * 2
                     + clocks([("R", device.target.max_input)])
                     + clocks([("W", 2), ("R", d)])))
        bus.log = []
        remote.read()
        (_, kind, count), = bus.log
        rows.append(("{}: one input read, {} bytes".format(name, count),
                     clocks([(kind, count)])))
    return rows


def main():
    print("| transaction | clocks | 100 kHz | 400 kHz | bus used at 100 reads/s, 100 kHz |")
    print("|---|---|---|---|---|")
    for name, n in table():
        share = "" if "start-up" in name else "{:.1f} %".format(n * 100 / 100000 * 100)
        print("| {} | {} | {:.2f} ms | {:.2f} ms | {} |".format(
            name, n, n / 100, n / 400, share))


if __name__ == "__main__":
    main()
