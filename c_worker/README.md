# fg4_capture — C worker for the FG-4 PIO driver

This directory contains the standalone C program that owns the RP1 PIO
state machines and streams period counts to stdout. The Python package
(`fg4.FG4Sensor`) runs this binary as a subprocess and parses its
output.

## Why a C worker (not Python ctypes)

The PIOlib public API is mostly `static inline` functions defined in
the headers (`hardware/pio.h`). They are inlined into the calling
binary at compile time and never appear as exported symbols in
`libpio.so`. Python's `ctypes` can only call exported symbols, so a
direct Python wrapper around PIOlib is not possible without a C shim
anyway. Putting the whole capture loop in C is simpler, faster, and
easier to debug (you can run `./fg4_capture --mock` standalone and
watch its stdout).

## Build (on the Pi)

Prereqs:

  - `raspberrypi/utils/piolib` built with `-DBUILD_SHARED_LIBS=ON` and
    installed (`libpio.so` + headers under `/usr/local/`)
  - `raspberrypi/pico-sdk/tools/pioasm` installed to `/usr/local/bin/`
  - `gcc` (`apt install build-essential`)

Then:

```
cd c_worker
make
```

You should see `pioasm` run on `../src/fg4/pio_capture.pio` to produce
`pio_capture.pio.h`, then `gcc` link `fg4_capture`. To install
system-wide:

```
sudo make install      # copies to /usr/local/bin/fg4_capture
```

## Run

```
./fg4_capture --mock              # synthetic data, no hardware needed
./fg4_capture                     # real /dev/pio0 with default pins X=17 Y=27 Z=22
./fg4_capture --pins X=4,Y=5,Z=6  # custom pins (BCM numbering)
```

stdout format: one line per measurement, `<axis_id> <period_counts>\n`
where axis_id is 0/1/2 for X/Y/Z and period_counts is ref-clock ticks
between two consecutive rising edges on that axis's input.

stderr: human-readable status / errors.

Stop cleanly with `Ctrl-C` (SIGINT) or `kill <pid>` (SIGTERM).

## Wiring this into Python

`fg4.FG4Sensor(subprocess_path="./fg4_capture", mock=False).start()`
will spawn the binary, read its stdout in a background thread, and
expose the latest reading per axis via `.read()`. See the top-level
README for the full Python API.
