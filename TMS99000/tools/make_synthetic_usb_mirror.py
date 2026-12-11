#!/usr/bin/env python3
"""Generate passive-recording fixtures with fabricated bytes; no device access."""
import argparse
from pathlib import Path
from ti990_usb_mirror import USBMirror, RX, TX
from validate_usb_mirror import validate


def generate(directory):
    r=USBMirror(directory,dict(port='SYNTHETIC-NO-HARDWARE',channels=10,
        translation_mode='off',software_revision='fabricated-fixture-v1',synthetic=True))
    if not r.ready.wait(5) or r.error:
        raise RuntimeError(r.error or 'fixture initialization timed out')
    tx1=b'\x1d1PRINT "HELLO"\r\x1d'
    rx1=b'\x1d1HELLO\x00'+b'A'*45+b'\x1d'
    tx2=b'0STATUS\r'
    rx2=b'\x1d WORLD\r\n\x1d0PANEL\r\n'
    r.record(TX,tx1); r.record(RX,rx1)
    r.request_rotate(); r.poll_controls(dict(rx_ch=1,rx_esc=True,tx_ch=1,tx_esc=True))
    r.record(TX,tx2); r.record(RX,rx2)
    if not r.close(dict(rx_ch=0,rx_esc=False,tx_ch=0,tx_esc=False)):
        raise RuntimeError(r.error)
    result=validate([directory])
    if result['issues']:raise RuntimeError(result['issues'])
    return r.manifest_path

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('directory')
    args=ap.parse_args()
    print('Synthetic fixture only; not hardware evidence:',generate(Path(args.directory)))
