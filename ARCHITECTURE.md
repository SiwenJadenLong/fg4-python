# fg4 architecture

Version 0.2.0 — pivoted 2026-06-03.

## Signal path

```
FG-4 X/Y/Z square waves (5 V, 50-120 kHz)
        |
        v
BSS138 N-channel MOSFET level shifters (5 V -> 3.3 V)
        |
        v
Raspberry Pi 5 GPIO inputs:
    X -> BCM GPIO 17
    Y -> BCM GPIO 27
    Z -> BCM GPIO 22
        |
        v
RP1 SoC PIO block (4 state machines; we use 3)
    Each SM runs `pio_capture.pio`, a reciprocal period counter.
    Counts ref-clock ticks between consecutive rising edges and
    pushes the count to its RX FIFO.
        |
        v (via /dev/pio0 ioctl, raspberrypi/piolib userspace driver)
        |
fg4.pio_loader (ctypes wrapper around libpiolib.so)
        |
        v
fg4.sensor.FG4Sensor.read()
    period_counts -> Hz via fg4.calibration.period_counts_to_hz
    Hz -> nT via fg4.calibration.hz_to_nT (2 nT/Hz nominal)
    returns Reading(x_nT, y_nT, z_nT, temp_c=None, timestamp)
```

## Why this changed

The previous design assumed an external RP2040 dev board doing the
PIO period capture and exposing the counts to the Pi via an I²C
register map (the now-removed `PROTOCOL.md`). That added a part to
buy, a firmware repo to maintain, and an extra I²C bus to wire.

The Pi 5's RP1 chip *already* contains a PIO block that is functionally
identical to the RP2040's. `raspberrypi/piolib` exposes it to userspace.
So we keep all the determinism benefits of PIO period counting (sub-µs
edge timing, scheduler-immune) without any external MCU.

## PIO program (`src/fg4/pio_capture.pio`)

Reciprocal period counter, one instance per axis:

1. Sync to a rising edge on the input pin.
2. Load X = `0xFFFFFFFF` (we'll subtract from this on the host).
3. Each ref-clock tick: `jmp x-- check_edge` decrements X.
4. On the next rising edge: `in x, 32` + `push noblock` sends X to FIFO.
5. Loop.

Host conversion: `period_counts = 0xFFFFFFFF - fifo_word`,
then `hz = ref_clk_hz / period_counts` (default ref_clk_hz = 125 MHz).

## PIOlib binding

We use ctypes to wrap `libpiolib.so` (`fg4/pio_loader.py`). There is
no official Python binding upstream; ctypes avoids any build step and
lets the package import cleanly on macOS / CI — the `dlopen` only
happens inside `FG4Sensor._init_pio()`, and `mock=True` skips it
entirely.

## Testing without hardware

`FG4Sensor(mock=True)` skips PIO init and exposes
`_inject_mock_period(sm_index, period_counts)`. The unit tests in
`tests/test_sensor.py` use this to feed known period counts through
the full conversion pipeline. On a Pi 5 with libpiolib built with
`-DPIO_MOCK=1`, the same FIFO-injection path is available against
real PIO state machines via `pio_loader.inject_fifo_word`.
