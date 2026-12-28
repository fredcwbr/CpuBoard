CC      := gcc
CFLAGS  := -std=c99 -O2 -Wall -Wextra -Werror -Iinclude

SRCS    := src/tms99000.c src/tms99000_uart.c src/tms99000_mon.c \
           src/ti990_mmu.c src/ti990_ds10.c src/ti990_exfat.c src/ti990_pager.c src/ti990_devtab.c src/ti990_memstat.c src/ti990_mux.c src/ti990_rtc.c src/ti990_ds1307.c src/ti990_rgb.c src/main_host.c
HDRS    := include/tms99000.h include/tms99000_uart.h include/tms99000_mon.h \
           include/ti990_mmu.h include/ti990_ds10.h include/ti990_exfat.h include/ti990_pager.h include/ti990_devtab.h include/ti990_memstat.h include/ti990_mux.h include/ti990_rtc.h include/ti990_ds1307.h include/ti990_rgb.h
TARGET  := tms99000_test

.PHONY: all test clean

all: $(TARGET)

$(TARGET): $(SRCS) $(HDRS)
	$(CC) $(CFLAGS) $(SRCS) -o $(TARGET)

test: $(TARGET)
	./$(TARGET)

clean:
	rm -f $(TARGET)
