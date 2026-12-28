cmake_minimum_required(VERSION 3.13)

if(NOT DEFINED ENV{PICO_SDK_PATH} OR NOT EXISTS "$ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake")
    if(EXISTS "$ENV{HOME}/pico-sdk/external/pico_sdk_import.cmake")
        set(ENV{PICO_SDK_PATH} "$ENV{HOME}/pico-sdk")
        set(PICO_SDK_PATH "$ENV{HOME}/pico-sdk")
    endif()
endif()

include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(tms99000_rp2040 C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(tms99000_rp2040
    src/tms99000.c
    src/tms99000_uart.c
    src/tms99000_mon.c
    src/ti990_mmu.c
    src/ti990_ds10.c
    src/ti990_sd.c
    src/ti990_exfat.c
    src/ti990_pager.c
    src/ti990_devtab.c
    src/ti990_memstat.c
    src/ti990_mux.c
    src/ti990_rtc.c
    src/ti990_ds1307.c
    src/ti990_rgb.c
    src/main_rp2040.c
)

target_include_directories(tms99000_rp2040 PRIVATE
    ${CMAKE_CURRENT_LIST_DIR}/include
)

target_compile_options(tms99000_rp2040 PRIVATE -Wall -Wextra)
target_compile_definitions(tms99000_rp2040 PRIVATE
    CFG_TUD_CDC_TX_BUFSIZE=4096
    CFG_TUD_CDC_RX_BUFSIZE=256
    PICO_STDIO_USB_STDOUT_TIMEOUT_US=500000
)

target_link_libraries(tms99000_rp2040 pico_stdlib hardware_spi hardware_i2c)

pico_enable_stdio_usb(tms99000_rp2040 1)
pico_enable_stdio_uart(tms99000_rp2040 1)

pico_add_extra_outputs(tms99000_rp2040)
