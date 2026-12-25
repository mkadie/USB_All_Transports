# SPDX-License-Identifier: MPL-2.0
"""Bench, host side: checks a board running bench_device.py and times it.

Each round writes an LED report and waits for the key report that answers it. Prints
one CSV line per run, ready for docs/MEASUREMENTS.md.
"""

import time

import usb_all_transports as uat

if hasattr(time, "ticks_us"):           # MicroPython
    now, since = time.ticks_us, lambda t: time.ticks_diff(time.ticks_us(), t)
else:
    now, since = time.monotonic_ns, lambda t: (time.monotonic_ns() - t) // 1000

TIMEOUT_US = 100000


def run(port, rounds=500, between=lambda: None):
    host = uat.Host(port)
    devices = host.scan()
    if not devices:
        raise RuntimeError("no device found; errors: {}".format(host.errors))
    device = devices[0]
    print("found", device)
    times = []
    wrong = 0
    for i in range(rounds):
        value = i % 31 + 1              # five LED bits, never 0
        start = now()
        device.write(bytes((value,)))
        between()
        while True:
            got = device.read()
            if got is not None:
                times.append(since(start))
                wrong += got[1] != uat.keyboard_report(modifiers=value)
                break
            if since(start) > TIMEOUT_US:
                break
    idle = now()
    for _ in range(100):
        device.read()
    idle = since(idle) // 100
    times.sort()
    result = {"rounds": rounds, "answered": len(times), "wrong": wrong,
              "median_us": times[len(times) // 2] if times else None,
              "max_us": times[-1] if times else None, "poll_us": idle}
    print("rounds,answered,wrong,median_us,max_us,poll_us")
    print("{rounds},{answered},{wrong},{median_us},{max_us},{poll_us}".format(**result))
    print("PASS" if len(times) == rounds and not wrong else "FAIL")
    return result


def main():
    try:
        import board
        i2c = board.STEMMA_I2C() if hasattr(board, "STEMMA_I2C") else board.I2C()
    except ImportError:
        from machine import I2C, Pin
        i2c = I2C(0, scl=Pin(5), sda=Pin(4), freq=100000)
    run(uat.I2CHostPort(i2c))


if __name__ == "__main__":
    main()
