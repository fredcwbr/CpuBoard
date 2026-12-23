"""Offline, relocation-driven TMS9900 extension builder; NEVER writes media.
TI baseline code remains TI's. New patch: Frederico Carlos Wilhelms with
Academia Co-scientist / Academia.edu (GPT-6.1 Sol), December 20, 2026.
This deliberately small emitter is not a general TI assembler or DX10 linker.
"""
from pathlib import Path
import hashlib
import json
import struct

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / 'fixtures.json'
MARKER = b'\x0c' * 6 + b'\n'


def word(n):
    return struct.pack('>H', n & 65535)


class Asm:
    """Symbolic extension, with explicit absolute-word and PC-relative fixups."""
    def __init__(self, base, name):
        if base & 1 or not 0 <= base < 65536:
            raise ValueError('even 16-bit extension base required')
        self.base, self.name = base, name
        self.buf = bytearray()
        self.labels, self.fixups, self.lines = {}, [], []

    @property
    def pc(self):
        return self.base + len(self.buf)

    def label(self, name):
        if name in self.labels:
            raise ValueError('duplicate label')
        self.labels[name] = self.pc
        self.lines.append((self.pc, name + ':'))

    def emit(self, text, *values):
        self.lines.append((self.pc, '       ' + text))
        for v in values:
            if isinstance(v, str):
                self.fixups.append({'offset': len(self.buf), 'kind': 'absolute16', 'symbol': v})
                self.buf.extend(b'\0\0')
            else:
                self.buf.extend(word(v))

    def jump(self, mnemonic, opcode, target):
        self.lines.append((self.pc, '       ' + mnemonic + ' ' + target))
        self.fixups.append({'offset': len(self.buf), 'kind': 'relative8_words', 'symbol': target})
        self.buf.extend(word(opcode))

    def branch(self, dest, text=None):
        self.emit('B @' + (text or (dest if isinstance(dest, str) else f'>{dest:04X}')), 0x0460, dest)

    def finish(self):
        if self.pc > 65536:
            raise ValueError('extension wraps 16-bit memory')
        b = self.buf.copy()
        for fix in self.fixups:
            at, dest = fix['offset'], self.labels[fix['symbol']]
            if fix['kind'] == 'absolute16':
                b[at:at+2] = word(dest)
            else:
                delta = dest - (self.base + at + 2)
                if delta & 1 or not -256 <= delta <= 254:
                    raise ValueError('short branch out of range')
                b[at+1] = delta // 2 & 255
        return bytes(b)

    def source(self):
        # Local labels are relocatable. Original-image references remain explicit
        # absolute constants: relocating an original linked image is NOT supported.
        return ('* Offline extension only; external native references are absolute.\n'
                '* TI original code; new work assisted by Academia Co-scientist / Academia.edu, GPT-6.1 Sol.\n'
                '* RORG object must be placed by a real reviewed native link/layout.\n'
                '       RORG 0\n' + '\n'.join(s.rstrip(':') for _, s in self.lines) + '\n       END\n')


def worker(base):
    a = Asm(base, 'worker')
    a.label('START')
    a.emit('CLR @SEEN', 0x04e0, 'SEEN')
    a.emit('CLR @TRIED', 0x04e0, 'TRIED')
    a.branch(0x095a)
    a.label('FIRST')
    a.emit('MOVB @>0004(R1),R0', 0xd021, 4)
    a.emit('ANDI R0,>2000', 0x0240, 0x2000)
    a.jump('JEQ', 0x1300, 'MORE')
    a.emit('SETO @SEEN', 0x0720, 'SEEN')
    a.branch(0x0680)
    a.label('MORE')
    a.branch(0x0a34)
    a.label('LAST')
    a.emit('MOV @>08B4,R0', 0xc020, 0x08b4)
    a.jump('JNE', 0x1600, 'RETRY')
    a.emit('SETO @SEEN', 0x0720, 'SEEN')
    a.branch(0x0680)
    a.label('RETRY')
    a.branch(0x0ad8)
    a.label('ICLOSE')
    a.emit('BL *R10', 0x069a)
    a.emit('DATA >0A0E,ICFAIL', 0x0a0e, 'ICFAIL')
    a.branch(0x0680)
    a.label('ICFAIL')
    a.emit('SOC @>0624,@>0004(R9)', 0xea60, 0x0624, 4)
    a.branch(0x0680)
    a.label('FINAL')
    a.emit('MOV @SEEN,R0', 0xc020, 'SEEN')
    a.jump('JEQ', 0x1300, 'CLOSE')
    a.emit('MOV @ENABLE,R0', 0xc020, 'ENABLE')
    a.jump('JEQ', 0x1300, 'CLOSE')
    a.emit('MOV @>0004(R9),R0', 0xc029, 4)
    # Existing input/output error + hold/control bits; never PAGE EJECT >0040.
    a.emit('ANDI R0,>3700', 0x0240, 0x3700)
    a.jump('JNE', 0x1600, 'CLOSE')
    a.emit('CLR R0', 0x04c0)
    a.emit('MOVB @>0003(R2),R0', 0xd022, 3)
    a.emit('SRL R0,8', 0x0980)
    a.emit('C @LUNO,R0', 0x8020, 'LUNO')
    a.jump('JNE', 0x1600, 'CLOSE')
    a.emit('MOV @TRIED,R0', 0xc020, 'TRIED')
    a.jump('JNE', 0x1600, 'CLOSE')
    # Latch BEFORE issuing a request that could have partially reached the sink.
    a.emit('SETO @TRIED', 0x0720, 'TRIED')
    a.emit('MOVB @EOFOP,@>0002(R2)', 0xd8a0, 'EOFOP', 2)
    a.emit('BL *R10', 0x069a)
    a.emit('DATA >0C0A,EOFAIL', 0x0c0a, 'EOFAIL')
    a.branch('CLOSE')
    a.label('EOFAIL')
    a.emit('SOC @>0626,@>0004(R9)', 0xea60, 0x0626, 4)
    a.label('CLOSE')
    a.branch(0x09e0)
    for label, v in [('SEEN', 0), ('TRIED', 0), ('ENABLE', 0), ('LUNO', 0xffff), ('EOFOP', 0x0d00)]:
        a.label(label)
        a.emit(f'DATA >{v:04X}', v)
    a.finish()
    return a


def driver(base, native):
    a = Asm(base, 'driver')
    a.label('LPEND')
    # R5 is a count scratch register initialized to zero by native LP entry.
    # Do not clobber another driver register or change >0E / >02 dispatch.
    a.emit('MOV @ENABLE,R5', 0xc160, 'ENABLE')
    a.jump('JEQ', 0x1300, 'LEGACY')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'LEGACY')
    a.emit('LI R7,FRAME', 0x0207, 'FRAME')
    a.emit('LI R5,>0008', 0x0205, 8)
    a.branch(native + 0x7a)
    a.label('LEGACY')
    a.emit('CLR R5', 0x04c5)
    a.branch(native + 0x76)
    a.label('ENABLE')
    a.emit('DATA >0000', 0)
    a.label('CB')
    a.emit('DATA >FFFF', 0xffff)
    a.label('FRAME')
    # Leading LF fences any final unterminated native data line. Marker proper
    # is the following seven bytes, never just appended to a payload record.
    a.emit('BYTE >0A,>0C,>0C,>0C,>0C,>0C,>0C,>0A', 0x0a0c, 0x0c0c, 0x0c0c, 0x0c0a)
    a.finish()
    return a


def load_fixtures():
    f = json.loads(FIXTURES.read_text())
    for name, item in f['modules'].items():
        actual = hashlib.sha256(bytes.fromhex(item['hex'])).hexdigest()
        if actual != item['sha256']:
            raise ValueError('fixture digest mismatch: ' + name)
    return f


def build(worker_base=0x9000, driver_base=0xa000, variant='VCONC'):
    fixtures = load_fixtures()
    if variant not in ('VCONC', 'D300C'):
        raise ValueError('unknown LP variant')
    w = worker(worker_base)
    d = driver(driver_base, fixtures['modules'][variant]['origin'])
    regions = [(0x580, 0x580 + len(bytes.fromhex(fixtures['modules']['BCA']['hex'])))]
    regions += [(fixtures['modules'][n]['origin'], fixtures['modules'][n]['origin'] + len(bytes.fromhex(fixtures['modules'][n]['hex']))) for n in ('OQCOPY', variant)]
    regions += [(w.base, w.pc), (d.base, d.pc)]
    for i, (lo, hi) in enumerate(regions):
        for lo2, hi2 in regions[i+1:]:
            if max(lo, lo2) < min(hi, hi2):
                raise ValueError('extension/native regions overlap')
    def change(at, before, after):
        return dict(address=at, expected=before, replacement=after)
    hooks = [
        change(0x0934, word(0x095a).hex(), word(w.labels['START']).hex()),
        change(0x0946, word(0x0a0e).hex(), word(w.labels['ICLOSE']).hex()),
        change(0x094c, word(0x09e0).hex(), word(w.labels['FINAL']).hex()),
        change(0x0a2a, 'd0210004', (word(0x0460)+word(w.labels['FIRST'])).hex()),
        change(0x0ad2, 'c02008b4', (word(0x0460)+word(w.labels['LAST'])).hex())]
    native = fixtures['modules'][variant]['origin']
    dhooks = [change(native+0x38, word(native+0x76).hex(), word(d.labels['LPEND']).hex())]
    def packet(a, name, h):
        return dict(baseline=fixtures['modules'][name]['sha256'], native_origin=fixtures['modules'][name]['origin'],
                    extension_base=a.base, extension_hex=a.finish().hex(), symbols=a.labels,
                    relocations=a.fixups, hooks=h)
    return dict(format='offline-native-eoj-experiment-v1', deployment_ready=False,
                allocation_verified=False, variant=variant, marker_hex=MARKER.hex(),
                driver_prefix_lf=True, worker=packet(w,'OQCOPY',hooks),
                driver=packet(d,variant,dhooks))


def apply_in_memory(module, origin, item):
    """Hash/expected-byte guarded application to a copy. No disk-writing API."""
    if hashlib.sha256(module).hexdigest() != item['baseline']:
        raise ValueError('wrong baseline; already-patched inputs also refused')
    result = bytearray(module)
    for h in item['hooks']:
        i, before, after = h['address']-origin, bytes.fromhex(h['expected']), bytes.fromhex(h['replacement'])
        if i < 0 or i+len(before)>len(result) or len(before)!=len(after):
            raise ValueError('bad hook extent')
        if result[i:i+len(before)] != before:
            raise ValueError('hook bytes do not match')
        result[i:i+len(after)] = after
    return bytes(result)


def export(out):
    """Write source and review packets only, never an installed image/binary."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for variant in ('VCONC','D300C'):
        p = build(variant=variant)
        (out / (variant+'-offline-patch.json')).write_text(json.dumps(p,indent=2)+'\n')
        a = driver(p['driver']['extension_base'], load_fixtures()['modules'][variant]['origin'])
        (out / (variant+'-driver-extension.asm')).write_text(a.source())
    (out/'worker-extension.asm').write_text(worker(0x9000).source())


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description='Export disabled offline review packets; no media installation exists')
    p.add_argument('--out', required=True)
    export(p.parse_args().out)
