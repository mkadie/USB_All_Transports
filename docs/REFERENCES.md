# References

Every source used, and what for. Read on 2026-12-25 unless noted. Files from GitHub were
read on their main branches that day.

## The standards this library serves

1. M. Kadie, *Assistive Device Communication Standards for Interoperability*, draft 0.2.
   <https://github.com/mkadie/Standards-For-Assistive-Devices>. Used: HID-BASIS (same
   bytes on every interface; open point 26), OIR-I2C (electrical rules, 1 ms stretch
   limit), I2C-ADDRESSES (0x64 to 0x67), MAPPING (the eight actions), LICENSE.

## Protocols

2. Microsoft, *HID Over I2C Protocol Specification*, version 1.0.
   <https://learn.microsoft.com/en-us/previous-versions/windows/hardware/design/dn642101(v=vs.85)>.
   The basis of the I2C transport. The document states that it is provided under the
   Microsoft Community Promise. It is linked, not copied, here.
3. USB Implementers Forum, *Device Class Definition for HID 1.11* and *HID Usage Tables*.
   <https://www.usb.org/hid>. The boot keyboard layout and usages. *Cited from general
   knowledge; not re-read for this version.*

## Implementations compared

4. Linux kernel, `drivers/hid/i2c-hid/i2c-hid-core.c`.
   <https://github.com/torvalds/linux/blob/master/drivers/hid/i2c-hid/i2c-hid-core.c>.
   Command encoding, start-up order, the 60 ms wait after power-on, the 1 s reset limit,
   and carrying on when a device never confirms its reset. Behaviour was compared; no code
   was copied (the kernel is GPL-2.0).
5. Linux kernel, devicetree binding `hid-over-i2c.yaml`.
   <https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/input/hid-over-i2c.yaml>.
   Linux must be told the descriptor register and the interrupt.

## The Python platforms

6. CircuitPython `usb_hid`. <https://docs.circuitpython.org/en/latest/shared-bindings/usb_hid/>.
   `HIDDevice`, `enable`, `send_report` and `get_last_received_report` follow it.
7. CircuitPython `usb_host`. <https://docs.circuitpython.org/en/latest/shared-bindings/usb_host/>.
   The model for the connection point: a `Port` made from pins, with devices reached
   through a separate module.
8. CircuitPython `i2ctarget`. <https://docs.circuitpython.org/en/latest/shared-bindings/i2ctarget/>,
   with its sources `shared-bindings/i2ctarget/I2CTarget.c` and
   `ports/raspberrypi/common-hal/i2ctarget/I2CTarget.c`. The 16-byte FIFO and the
   short count that `write()` returns come from these sources, not from the documentation.
9. MicroPython `machine.I2CTarget`. <https://docs.micropython.org/en/latest/library/machine.I2CTarget.html>,
   with `ports/rp2/machine_i2c_target.c` of version 1.29.0. Hard-interrupt rules, and the
   extra read request after a refused last byte.
10. Adafruit Fruit Jam. <https://learn.adafruit.com/adafruit-fruit-jam>, with
    `ports/raspberrypi/boards/adafruit_fruit_jam/pins.c`: SDA is GPIO20, SCL is GPIO21.

## Devices

11. M. Kadie, *SipNPuff*. <https://github.com/mkadie/SipNPuff>, branch `i2c-target-badge`.
    Breath classifier, I2C pins, proposed breath mapping, and the 5 to 15 ms clock
    stretching recorded in its `docs/STANDARDS.md`.

## Prior work searched for

12. A web search for an existing HID over I2C library for MicroPython or CircuitPython
    found none. That is one search, not proof that there is none.
