# USB_All_Transports

**USB input devices, without the USB cable.** A Python library that carries USB HID
(keyboards, mice, switches, sip-and-puff) over other connections. The same code runs on
full Python, MicroPython and CircuitPython, as the **device** or as the **host**.

> **We are starting with I2C.** The transport is Microsoft's *HID over I2C 1.0*, the
> protocol introduced with Windows 8. The library is built so that more connections (SPI,
> serial, CAN and others) can be added without touching the rest:
> [docs/ADDING_A_TRANSPORT.md](docs/ADDING_A_TRANSPORT.md).

This is the companion code to the
**[Assistive Device Communication Standards for Interoperability](https://github.com/mkadie/Standards-For-Assistive-Devices)**,
whose rule is that every interface carries the same HID descriptor and the same report
bytes ([HID-BASIS.md](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/HID-BASIS.md)).

## Status: alpha

> **This is the alpha version of the first transport layer (I2C). It is untested on real
> hardware. Hardware testing will happen in early January 2027.** Expect changes.

Version 0.1.0:

| | tested how |
|---|---|
| Protocol, host and device | automated tests on Python 3.12 and 3.14, MicroPython 1.29.0 and CircuitPython 11.0.1 (Linux builds), over a simulated bus |
| CircuitPython and MicroPython device ports | tested against stand-ins for the boards' I2C modules |
| Fruit Jam and Sip-N-Puff examples | run in simulation, the second with the Sip-N-Puff's own breath code |
| Any real board, Windows or Linux's own driver | **not yet**. [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md) is where results go |

**What it carries.** HID only: input, output and feature reports. It is not general USB:
no drives, audio or serial ports.

**No security of its own.** Fine for wires; a radio or network transport must add pairing and
encryption ([what is needed](docs/ADDING_A_TRANSPORT.md#security)).

**Not for safety-critical control**
([HID-BASIS.md, rule 11](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/HID-BASIS.md#1-rules)).

## In ten lines

The *port* is where the library meets the hardware, as `usb_host.Port` is for USB in
CircuitPython.

```python
# Device (CircuitPython)
import board, usb_all_transports as uat
keyboard = uat.enable(uat.KEYBOARD, uat.I2CDevicePort(scl=board.SCL, sda=board.SDA))
keyboard.send_report(uat.keyboard_report(uat.SELECT))   # press
keyboard.send_report(uat.keyboard_report())             # release
while True:
    keyboard.poll(0.01)                                 # in place of time.sleep()
```

```python
# Host (CircuitPython)
import board, usb_all_transports as uat
device = uat.Host(uat.I2CHostPort(board.I2C())).scan()[0]
while True:
    report = device.read()                              # (report ID, bytes) or None
    if report:
        print(report)
```

## Documents

| for | document |
|---|---|
| using it: wiring, installing, examples, problems | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| adding SPI, serial, CAN ... | [docs/ADDING_A_TRANSPORT.md](docs/ADDING_A_TRANSPORT.md) |
| the scientific account: method, analysis, limits | [docs/TECHNICAL_PAPER.md](docs/TECHNICAL_PAPER.md) |
| results from real boards | [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md) |
| sources, and what each was used for | [docs/REFERENCES.md](docs/REFERENCES.md) |
| what was decided, when and why | [docs/HISTORY.md](docs/HISTORY.md) |

## Tests

```
python -m pytest
micropython tests/test_all.py
```

## Licence

Code: [MPL-2.0](LICENSE). Documents: CC BY-SA 4.0. Both are the choices made in the
[standards' licence](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/LICENSE.md).
Microsoft, Windows, USB and other names belong to their owners and imply no endorsement.
Written with an AI system (Claude, Anthropic) under the direction of Michael "T-Rex" Kadie.
