# History

What was decided, when and why. Newest first. *Author* is Michael "T-Rex" Kadie; the rest
was chosen while drafting with Claude (Anthropic) and is open to the author's review.

## 2026-12-25: security

The author asked for security options through the whole chain of standards. The rules are in
the standards; here, ADDING_A_TRANSPORT.md now says what a radio or network transport owes.

## 2026-12-25: made public as an alpha

The author decided to publish, with a note that this is the alpha version of the first
transport layer, untested on real hardware, and that hardware testing will happen in early
January 2027.

## 2026-12-25: version 0.1.0

**The request (author).** A Python library for full Python, MicroPython and CircuitPython
that does USB over I2C as Microsoft did for Windows 8; host and device; I2C first, with
other protocols easy to add; a connection point to the hardware modelled on CircuitPython;
first tests on the Fruit Jam and the Sip-N-Puff; links both ways with the standards;
references, history, and documents for users and for science.

| decision | why |
|---|---|
| Carry HID, not all of USB | It is what Microsoft's protocol does and what the standards are based on |
| Follow HID over I2C 1.0 exactly | An existing standard, proposed for this job in HID-BASIS open point 26, so Linux and Windows should be able to use our devices |
| Ports as connection points | CircuitPython's `usb_host.Port(dp, dm)` does the same for USB |
| Device calls named after `usb_hid` | Code for USB moves over with few changes |
| Default address 0x64, scan 0x64 to 0x67 only | I2C-ADDRESSES.md |
| Descriptor register 0x0001 | The specification leaves it to the maker; this is its example's value. A shared default lets a host find devices with no devicetree |
| Polling works without an interrupt | STEMMA QT has no interrupt wire |
| A full queue replaces the newest waiting report of the same ID | The final state always arrives, so no key sticks |
| `HIDDevice` checks lengths against the descriptor | CircuitPython does not, and the mistake is hard to see on a wire |
| MPL-2.0 code, CC BY-SA 4.0 documents | The standards' LICENSE.md sets these for device libraries and text |

**Found on the way**

* CircuitPython's I2C target accepts 16 bytes at a time on RP2350 and reports a short
  count. Without a loop, the 30-byte HID descriptor would be cut off.
* The simulator's transaction log grew without limit and exhausted MicroPython's memory in
  a stress run. It is now off unless asked for.
* The descriptor parser accepted a descriptor with no collection. It now refuses it.

**Not done**: any run on real hardware; the description feature reports of HID-BASIS rule 5,
whose vendor page is still open; the optional idle and protocol commands, which are ignored
as the specification allows; the OIR core report.
