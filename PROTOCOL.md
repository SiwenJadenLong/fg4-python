# FG-4 RP2040 I²C Register Map

**Protocol version: 0.1.0** (subject to change before v1.0)

This document is the contract between the `fg4` Python driver and the RP2040 counter firmware. The RP2040 is an I²C **target** (slave); the host SBC is the I²C **controller** (master).

- Default I²C address: `0x42` (placeholder - firmware will pin this down)
- All multi-byte fields are **little-endian** (matches RP2040 native).
- Reads are register-addressed: master writes one byte (the register address), then issues a repeated-start read of the desired length.
- Reading past the end of the map is implementation-defined; firmware should return `0xFF`.

## Map

| Addr  | Name           | Size | Type      | Description |
|-------|----------------|------|-----------|-------------|
| 0x00  | `WHO_AM_I`     | 1    | u8        | Identity byte. **Expected: 0xF4.** Mismatch -> `FG4ProtocolMismatch`. |
| 0x01  | `STATUS`       | 1    | u8 bitmask | See bit definitions below. |
| 0x02  | `REF_CLK_HZ`   | 4    | u32 LE    | RP2040 reference clock used for period counting, in hertz. Driver computes `hz_axis = REF_CLK_HZ / PERIOD_axis`. Typical: 125_000_000 (125 MHz). |
| 0x06  | `PERIOD_X`     | 4    | u32 LE    | Reference-clock counts in one FG-4 X-axis period. `0` = no edges seen yet / not ready. Valid range corresponds to 50-120 kHz (e.g. at 125 MHz ref: 1042..2500 counts). |
| 0x0A  | `PERIOD_Y`     | 4    | u32 LE    | Same as `PERIOD_X` for Y axis. |
| 0x0E  | `PERIOD_Z`     | 4    | u32 LE    | Same as `PERIOD_X` for Z axis. |
| 0x12  | `TEMP_RAW`     | 2    | u16 LE    | Raw NTC ADC reading. RP2040 ADC is 12-bit; firmware MUST right-justify (LSB = ADC bit 0, bits 12-15 = 0). Conversion to °C is TODO pending the NTC β-value (Katherine to confirm part number). |
| 0x14  | `VSUPPLY_mV`   | 2    | u16 LE    | Measured 5 V rail in millivolts. **Optional / v0.2.** Used for ~3.5 %/V supply compensation (FG-4 manual V1.1 p.3). If firmware can't measure it, it sets `STATUS` bit 7 and writes 0. |
| 0x16  | `CONFIG`       | 1    | u8 bitmask | Configuration. R/W. bit0 = `averaging_enable`; bits 1-3 = `averaging_N` (`2^N` samples averaged in firmware, N in 0..7); bits 4-7 reserved (must read as 0). |

## STATUS bits (0x01)

| Bit | Name              | Meaning |
|-----|-------------------|---------|
| 0   | `data_ready`      | 1 = all three axes have a valid period this cycle. If 0, the driver raises `FG4NotReady`. |
| 1   | `x_err`           | 1 = X channel timed out / no edges. Driver raises `FG4ChannelError(channel='x')`. |
| 2   | `y_err`           | 1 = Y channel timed out / no edges. |
| 3   | `z_err`           | 1 = Z channel timed out / no edges. |
| 4   | `temp_err`        | 1 = `TEMP_RAW` is invalid (ADC failure / not yet sampled). |
| 5   | reserved          | Read as 0. |
| 6   | reserved          | Read as 0. |
| 7   | `vsupply_warning` | 1 = `VSUPPLY_mV` is missing/invalid OR rail is out of tolerance for the ±3.5 %/V compensation to be meaningful. |

## Not-ready behavior

When `STATUS.data_ready == 0`, the firmware MUST still return whatever it has in the period registers (no partial reads), and the driver MUST raise `FG4NotReady` rather than convert stale data. Polling cadence is up to the host - 100 Hz is reasonable.

## Versioning

The driver carries `PROTOCOL_VERSION = "0.1.0"` and the firmware exposes the same value via `WHO_AM_I` semantics. **Any breaking change to this map bumps the minor version and a new `WHO_AM_I` value.** Treat this document and `src/fg4/registers.py` as the single source of truth - they MUST stay in sync.

## Open items before v1.0

- Confirm NTC part number / β-value -> wire up `TEMP_RAW` -> °C in `sensor.py`.
- Decide whether `CONFIG` writes should be persisted in RP2040 flash or re-applied on every host boot.
- Finalize `VSUPPLY_mV` semantics (sample rate, smoothing) and turn supply compensation on by default.
- Lock the I²C address (currently `0x42` placeholder).
