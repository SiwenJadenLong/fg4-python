# fg4

Python driver for the **FG-4 three-axis fluxgate magnetometer**, running directly on a **Raspberry Pi 5**. Each FG-4 axis outputs a 50-120 kHz square wave whose period encodes the magnetic field at 2 nT/Hz across ±70 µT. We read all three axes with three of the four PIO state machines in the Pi 5's RP1 SoC — **no external MCU required**.

## Hardware

- FG-4 fluxgate magnetometer, 5 V supply
- BSS138 level shifter (5 V → 3.3 V) between FG-4 outputs and Pi GPIO
- Raspberry Pi 5 running Pi OS Bookworm (kernel 6.6+)
- [`raspberrypi/piolib`](https://github.com/raspberrypi/piolib) built and installed on the Pi (`libpiolib.so` in the standard library path)

## Pin assignments (BCM)

| Axis | GPIO |
| ---- | ---- |
| X    | 17   |
| Y    | 27   |
| Z    | 22   |

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the full signal path and PIO program.

## Install

Not yet on PyPI. From source:

```bash
git clone https://github.com/navya-lella/fg4-python.git
cd fg4-python
pip install -e ".[dev]"
```

## Quick start (on a Pi 5)

```python
from fg4 import FG4Sensor

sensor = FG4Sensor()  # claims 3 RP1 PIO state machines on GPIO 17/27/22
reading = sensor.read()
print(reading.x_nT, reading.y_nT, reading.z_nT)
```

## Testing without hardware

The driver supports a `mock=True` mode that bypasses PIOlib entirely and lets tests feed synthetic period counts:

```python
from fg4 import FG4Sensor, SM_X

sensor = FG4Sensor(mock=True, ref_clk_hz=125_000_000)
sensor._inject_mock_period(SM_X, 1_250)  # 100 kHz
print(sensor.read().x_nT)  # 200_000.0
```

Run the suite:

```bash
pytest -q
```

## API

- `FG4Sensor(pin_x=17, pin_y=27, pin_z=22, ref_clk_hz=125_000_000, *, sensitivity_nT_per_hz=2.0, mock=False)`
- `FG4Sensor.read() -> Reading` — `(x_nT, y_nT, z_nT, temp_c, timestamp)`
- `FG4Sensor.read_raw() -> RawReading` — raw period counts per axis
- `FG4Sensor.set_offsets(x, y, z)` — per-axis Hz offsets for zero-field calibration
- Pure math in `fg4.calibration`: `period_counts_to_hz`, `hz_to_nT`, `period_counts_to_nT`, `validate_field_nT`

## License

MIT. See [`LICENSE`](LICENSE).

## Status

Alpha, v0.2.0. PIO program is written; PIOlib ctypes wrapper is in place but the exact symbol bindings need bring-up confirmation against the installed `libpiolib.so` on the Pi.
