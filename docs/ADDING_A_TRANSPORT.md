# Adding a transport

I2C is only the first. Everything above [transport.py](../usb_all_transports/transport.py)
is unaware of it, and `loopback.py`, about 100 lines with no I2C in it, passes the same
checks. Copy that file to begin.

```
   your program          your program
        |                     |
   Host, RemoteDevice    enable(), send_report()        transport-neutral
        |                     |
   HostTransport         DeviceTransport                the contract: transport.py
        |                     |
   HostPort              DevicePort                     connection points: pins, bus
        '------- wires -------'
```

## Steps

1. **Write four classes** in one module: a `HostPort`, a `HostTransport`, a `DevicePort`
   and a `DeviceTransport`. `transport.py` says what each method must do.
2. **Keep protocol and hardware apart**, as `hid_over_i2c.py` (bytes and state only) and
   `i2c_device_*.py` (one per platform) do. Then the protocol can be tested on a desktop.
3. **Add the transport to `links()`** in [tests/test_all.py](../tests/test_all.py). Every
   `test_transport_*` check then runs on it.
4. **Export the ports** in `usb_all_transports/__init__.py`, and record the sources in
   [REFERENCES.md](REFERENCES.md) and the decision in [HISTORY.md](HISTORY.md).

## Rules

* Report bytes are the same as on USB. Only the framing around them is yours.
* Use an existing standard where there is one.
* A lost connection raises `OSError`; bad data from the other side, `TransportError`.
* `read_input()` never waits.
* The last state always gets through. A full queue may drop a state in between, never the
  newest one, or a key sticks.
* Code that can run in an interrupt allocates no memory.

## Candidates

| transport | existing standard | state in the standards |
|---|---|---|
| SPI | HID over SPI (Microsoft, Windows 11) | [open for discussion](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/INTERFACES.md#7c-spi-and-can-to-define) |
| Serial | none; text lines `H?`, `G`, `O`, `R` | [draft 0.2](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/HID-BASIS.md#5-wire-rules-for-our-framings-from-the-dec-11-review) |
| CAN | none chosen; CAN XL or multi-frame | open for discussion |
| Bluetooth LE | HID over GATT | adopted, for when a device goes wireless |
| USB itself | USB HID | adopted. CircuitPython's `usb_hid` and `usb` could be wrapped the same way |

## Security

**This library has none: no pairing, passwords or encryption.** For wires inside or beside a
device (I2C, SPI, serial) it needs none. The proposed
[security standard](https://github.com/mkadie/Standards-For-Assistive-Devices/blob/main/standards/SECURITY.md) puts that duty elsewhere:

* **A radio or network transport must pair and encrypt**, using an established library such as
  TLS. Until it does, it should refuse any address outside its own computer.
* **Never carry a password over I2C or an unencrypted radio.**
* **Losing the link must be noticed** (`DeviceLost`), so that the host lets go of held keys and
  a machine that moves can stop.
