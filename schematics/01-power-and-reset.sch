v 20220529 2
T 1000 15200 9 16 1 0 0 0 1
CPUBOARD Rev 1 — Sheet 1: Power Entry (+5V Barrel Jack) & +3V3 Regulation
T 1000 14600 9 10 1 0 0 0 1
Input: +5V Barrel Jack -> F1 (1A) -> D1 (SS34) -> +5V Rail -> U5 (AMS1117-3.3) -> +3V3 Rail
T 1000 14200 9 10 1 0 0 0 1
Note: +2V5 rail for future shared-bus PHY is deferred to Rev 2 / expansion bridge.
C 2000 10000 1 0 0 power-jack-ra722pc.sym
{
T 2300 10300 8 10 1 1 0 0 1
refdes=J1
T 2300 10100 8 10 1 1 0 0 1
value=BARREL_5V
}
N 3800 10800 4400 10800 4
{
T 3850 10830 5 8 1 1 0 0 1
netname=VIN_5V_RAW
}
N 3800 10600 4400 10600 4
{
T 3850 10630 5 8 1 1 0 0 1
netname=GND
}
N 3800 10400 4400 10400 4
{
T 3850 10430 5 8 1 1 0 0 1
netname=GND
}
C 4000 10200 1 0 0 fuse-1.sym
{
T 4300 10500 8 10 1 1 0 0 1
refdes=F1
T 4300 10300 8 10 1 1 0 0 1
value=1A_POLY
T 4300 10100 8 8 0 1 0 0 1
footprint=1206
}
C 6000 10200 1 0 0 diode-1.sym
{
T 6300 10500 8 10 1 1 0 0 1
refdes=D1
T 6300 10300 8 10 1 1 0 0 1
value=SS34
T 6300 10100 8 8 0 1 0 0 1
footprint=SMA
}
C 8500 10000 1 0 0 capacitor-2.sym
{
T 8800 10300 8 10 1 1 0 0 1
refdes=C1
T 8800 10100 8 10 1 1 0 0 1
value=100uF_16V
T 8800 9900 8 8 0 1 0 0 1
footprint=ELEC_6MM
}
C 10500 10000 1 0 0 capacitor-1.sym
{
T 10800 10300 8 10 1 1 0 0 1
refdes=C2
T 10800 10100 8 10 1 1 0 0 1
value=100nF
T 10800 9900 8 8 0 1 0 0 1
footprint=0805
}
C 12500 10000 1 0 0 capacitor-2.sym
{
T 12800 10300 8 10 1 1 0 0 1
refdes=C3
T 12800 10100 8 10 1 1 0 0 1
value=100uF_10V
T 12800 9900 8 8 0 1 0 0 1
footprint=ELEC_6MM
}
C 14500 10000 1 0 0 capacitor-1.sym
{
T 14800 10300 8 10 1 1 0 0 1
refdes=C4
T 14800 10100 8 10 1 1 0 0 1
value=100nF
T 14800 9900 8 8 0 1 0 0 1
footprint=0805
}
C 12500 7500 1 0 0 resistor-1.sym
{
T 12800 7800 8 10 1 1 0 0 1
refdes=R1
T 12800 7600 8 10 1 1 0 0 1
value=10k
T 12800 7400 8 8 0 1 0 0 1
footprint=0805
}
C 14500 7500 1 0 0 capacitor-1.sym
{
T 14800 7800 8 10 1 1 0 0 1
refdes=C5
T 14800 7600 8 10 1 1 0 0 1
value=100nF
T 14800 7400 8 8 0 1 0 0 1
footprint=0805
}
N 2000 10100 3000 10100 4
{
T 2050 10130 5 8 1 1 0 0 1
netname=VIN_5V_RAW
}
N 2000 10000 3000 10000 4
{
T 2050 10030 5 8 1 1 0 0 1
netname=GND
}
N 7200 10300 11500 10300 4
{
T 7250 10330 5 8 1 1 0 0 1
netname=+5V
}
N 12000 10300 15500 10300 4
{
T 12050 10330 5 8 1 1 0 0 1
netname=+3V3
}
N 12500 7600 14500 7600 4
{
T 12550 7630 5 8 1 1 0 0 1
netname=CPLD_RST_N
}
