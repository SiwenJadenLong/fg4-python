# Build the fg4_capture PIO worker for Pi 5 (RP1).
#
# Usage:
#     make            -> builds ./fg4_capture
#     make clean      -> removes generated files
#     make install    -> installs to /usr/local/bin (requires sudo)
#
# Prereqs on the Pi:
#     - libpio.so + headers installed under /usr/local/         (raspberrypi/utils/piolib)
#     - pioasm installed under /usr/local/bin/                  (raspberrypi/pico-sdk/tools/pioasm)
#     - gcc (build-essential)
#
# The .pio file lives in ../src/fg4/pio_capture.pio so the Python package
# and the C worker share the same single source of truth for the PIO
# program. Build runs pioasm at compile time to emit a C-SDK header.

CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -Wno-unused-parameter
PREFIX  ?= /usr/local

PIOLIB_INCLUDE ?= $(PREFIX)/include/piolib
PIOLIB_LIB     ?= $(PREFIX)/lib
PIOASM         ?= $(PREFIX)/bin/pioasm

PIO_SRC := ../src/fg4/pio_capture.pio
PIO_HDR := pio_capture.pio.h

BIN := fg4_capture

.PHONY: all clean install

all: $(BIN)

$(PIO_HDR): $(PIO_SRC)
	@command -v $(PIOASM) > /dev/null || \
	  { echo "pioasm not found at $(PIOASM); install it from raspberrypi/pico-sdk/tools/pioasm" >&2; exit 1; }
	$(PIOASM) -o c-sdk $< $@

$(BIN): fg4_capture.c $(PIO_HDR)
	@test -d $(PIOLIB_INCLUDE) || \
	  { echo "PIOlib headers not found at $(PIOLIB_INCLUDE); install raspberrypi/utils/piolib" >&2; exit 1; }
	@test -f $(PIOLIB_LIB)/libpio.so || \
	  { echo "libpio.so not found at $(PIOLIB_LIB); rebuild PIOlib with -DBUILD_SHARED_LIBS=ON" >&2; exit 1; }
	$(CC) $(CFLAGS) -I$(PIOLIB_INCLUDE) -I. -o $@ fg4_capture.c -L$(PIOLIB_LIB) -lpio

install: $(BIN)
	install -m 0755 $(BIN) $(PREFIX)/bin/$(BIN)

clean:
	rm -f $(BIN) $(PIO_HDR)
