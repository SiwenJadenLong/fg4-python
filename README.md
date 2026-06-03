# fg4

Python driver for the **FG-4 three-axis fluxgate magnetometer**. The FG-4 outputs each axis as a 50-120 kHz square wave whose period encodes the magnetic field (about 2 nT per Hz). This library reads the sensor *indirectly* via an external **RP2040 counter MCU** that does the period capture in hardware (PIO state machines) and exposes the counts as I²C registers. The library is the I²C master that reads those registers, converts counts -> Hz -> nT, and exposes a clean public API.

## Hardware required

- **FG-4** fluxgate magnetometer (Bartington/equivalent), 5 V supply
- **RP2040** board running the matching counter firmware ([navya-lella/fg4-rp2040-firmware](https://github.com/navya-lella/fg4-rp2040-firmware) - link placeholder, repo not yet published)
- 3.3 V <-> 5 V **level shifter** between the FG-4 outputs and the RP2040 inputs
- A Linux SBC with I²C (Raspberry Pi 5 is the reference target, but any Blinka-supported board should work)

## Why an RP2040

The FG-4 axes are square waves up to 120 kHz, and the magnetic field is encoded in the *period*, not the amplitude. Linux GPIO polling can't time those edges reliably under load - jitter from scheduler latency dominates the signal. The FG-4 datasheet (V1.1, pp.2-4) explicitly recommends an external hardware counter. The RP2040's PIO state machines are perfect for this: they count a reference clock between two rising edges with sub-microsecond determinism, then the Pi reads the counts over I²C at whatever pace it wants.

## Install

```bash
pip install fg4
```

Not yet on PyPI. Install from source:

```bash
git clone https://github.com/navya-lella/fg4-python.git
cd fg4-python
pip install -e ".[dev]"
```

## Quick start

```python
import board, busio
from fg4 import FG4Sensor

i2c = busio.I2C(board.SCL, board.SDA)
sensor = FG4Sensor(i2c)
reading = sensor.read()
print(reading.x_nT, reading.y_nT, reading.z_nT)
```

## API

Public surface (see [`PROTOCOL.md`](PROTOCOL.md) for the I²C register map):

- `FG4Sensor(i2c, address=0x42, *, sensitivity_nT_per_hz=2.0)`
- `FG4Sensor.read() -> Reading` - returns `(x_nT, y_nT, z_nT, temp_c, timestamp)`
- `FG4Sensor.read_raw() -> RawReading` - raw period counts + status byte
- `FG4Sensor.set_offsets(x, y, z)` - per-axis Hz offsets for zero-field calibration
- Pure math in `fg4.calibration`: `period_counts_to_hz`, `hz_to_nT`, `period_counts_to_nT`, `validate_field_nT`

## License

MIT. See [`LICENSE`](LICENSE).

## Status

**Alpha, v0.1.0.** The I²C register map (see `PROTOCOL.md`) is **v0.1.0 and subject to change** before v1.0 - the contract is being finalized in lockstep with the RP2040 firmware. The I²C transport layer is currently stubbed; calibration math is complete and tested.
