"""Option A: Operation-aware DLE-escaped native framing extension for D300C (LPDSR).
Protocol: lp01-framed-eoj/1 (7-bit clean, default-off, gated on ENABLE != 0 and R4 == CB).
  - Ordinary DATA (Write ASCII >0B / Write Binary >0C): DLE (>10) doubled to >10 >10; all other bytes verbatim.
  - OPEN (>00):      >10 >4F >0D >0D  (DLE 'O' + preserved CR CR)
  - Write EOF (>0D): >10 >45          (DLE 'E')
  - CLOSE (>01):     >10 >43 >0D >0D >10 >5A (DLE 'C' + preserved CR CR + DLE 'Z')
  - Rewind (>0E), Close-with-EOF (>02), and all other printers/CBs remain 100% legacy.

TI original LPDSR code remains Texas Instruments work.
New Option A extension: Antigravity (Gemini Neon Medium) for Frederico Carlos Wilhelms,
building on prior native-eoj candidate by Academia Co-scientist / GPT-6.1 Sol.
"""
import hashlib
import patch

# D300C exact addresses (origin >5F00, length >043E, end >633E)
D300C_ORIGIN = 0x5F00
D300C_LENGTH = 0x043E
D300C_END = D300C_ORIGIN + D300C_LENGTH  # >633E

# Original D300C dispatch words and entry points (VCONC + >0340)
D300C_DISP_OPEN   = 0x5F1E  # orig >5F74
D300C_DISP_CLOSE  = 0x5F20  # orig >5F72
D300C_DISP_WASC   = 0x5F34  # orig >5F5A
D300C_DISP_WBIN   = 0x5F36  # orig >5F5A
D300C_DISP_WEOF   = 0x5F38  # orig >5F76
D300C_ORIG_OPEN   = 0x5F74
D300C_ORIG_CLOSE  = 0x5F72
D300C_ORIG_WRITE  = 0x5F5A
D300C_ORIG_WEOF   = 0x5F76
D300C_HANDOFF     = 0x5F7A

# Ring-buffer enqueue hook inside D300C (>6056 = VCONC >5D16):
#   6056 8924 0004 000A   C    @>0004(R4), @>000A(R4)
#   605C 1307             JEQ  >606C
#   605E DE77             MOVB *R7+, *R9+
#   6060 05A4 0004        INC  @>0004(R4)
#   6064 0605             DEC  R5
#   6066 15F3             JGT  >604E
D300C_RING_HOOK   = 0x605E  # replace 4 bytes: DE77 05A4 (wait: 605E..6063 is DE77 05A4 0004 = 6 bytes!)
D300C_RING_LOOP   = 0x604E
D300C_RING_DONE   = 0x6068  # SETO @>000C(R4)


def build_d300c_option_a(base=D300C_END, enable=0, cb=0xFFFF):
    """Build relocatable Option A extension for D300C at `base` (default >633E)."""
    a = patch.Asm(base, 'd300c_option_a')

    # --- OPEN (>00) handler ---
    a.label('LPOPEN')
    a.emit('CLR @ESCM', 0x04E0, 'ESCM')
    a.emit('CLR @PDLE', 0x04E0, 'PDLE')
    a.emit('MOV @ENABLE,R5', 0xC160, 'ENABLE')
    a.jump('JEQ', 0x1300, 'LEGOPN')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'LEGOPN')
    a.emit('LI R7,FOPEN', 0x0207, 'FOPEN')
    a.emit('LI R5,>0004', 0x0205, 4)
    a.branch(D300C_HANDOFF)
    a.label('LEGOPN')
    a.emit('CLR R5', 0x04C5)
    a.branch(D300C_ORIG_OPEN)

    # --- CLOSE (>01) handler ---
    a.label('LPCLOS')
    a.emit('CLR @ESCM', 0x04E0, 'ESCM')
    a.emit('CLR @PDLE', 0x04E0, 'PDLE')
    a.emit('MOV @ENABLE,R5', 0xC160, 'ENABLE')
    a.jump('JEQ', 0x1300, 'LEGCLS')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'LEGCLS')
    a.emit('LI R7,FCLOSE', 0x0207, 'FCLOSE')
    a.emit('LI R5,>0006', 0x0205, 6)
    a.branch(D300C_HANDOFF)
    a.label('LEGCLS')
    a.emit('CLR R5', 0x04C5)
    a.branch(D300C_ORIG_CLOSE)

    # --- Write EOF (>0D) handler ---
    a.label('LPEOJ')
    a.emit('CLR @ESCM', 0x04E0, 'ESCM')
    a.emit('CLR @PDLE', 0x04E0, 'PDLE')
    a.emit('MOV @ENABLE,R5', 0xC160, 'ENABLE')
    a.jump('JEQ', 0x1300, 'LEGEOF')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'LEGEOF')
    a.emit('LI R7,FEOJ', 0x0207, 'FEOJ')
    a.emit('LI R5,>0002', 0x0205, 2)
    a.branch(D300C_HANDOFF)
    a.label('LEGEOF')
    a.emit('CLR R5', 0x04C5)
    a.branch(D300C_ORIG_WEOF)

    # --- Write ASCII (>0B) / Write Binary (>0C) entry wrapper ---
    a.label('LPWRT')
    a.emit('CLR @PDLE', 0x04E0, 'PDLE')
    a.emit('CLR @ESCM', 0x04E0, 'ESCM')
    a.emit('MOV @ENABLE,R5', 0xC160, 'ENABLE')
    a.jump('JEQ', 0x1300, 'LEGWRT')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'LEGWRT')
    a.emit('SETO @ESCM', 0x0720, 'ESCM')
    a.label('LEGWRT')
    a.emit('CLR R5', 0x04C5)
    a.branch(D300C_ORIG_WRITE)

    # --- Ring-buffer byte-copy hook (replaces >605E: MOVB *R7+,*R9+ / INC @>0004(R4)) ---
    # Note: R0 is scratch here (caller's R0 is reloaded at >608E before CRU send).
    # We must NOT clobber R4, R5, R7, R9, R10!
    a.label('RBYTE')
    a.emit('MOV @ESCM,R0', 0xC020, 'ESCM')
    a.jump('JEQ', 0x1300, 'RNORM')
    a.emit('C @CB,R4', 0x8120, 'CB')
    a.jump('JNE', 0x1600, 'RNORM')
    a.emit('MOV @PDLE,R0', 0xC020, 'PDLE')
    a.jump('JNE', 0x1600, 'RPDLE')
    a.emit('MOVB *R7,R0', 0xD017)
    a.emit('CB @DLEB,R0', 0x9020, 'DLEB')
    a.jump('JNE', 0x1600, 'RNORM')
    # First byte of DLE escape: emit >10, advance R7, set PDLE, do NOT dec R5 yet!
    a.emit('INC R7', 0x0587)
    a.emit('MOVB @DLEB,*R9+', 0xDE60, 'DLEB')
    a.emit('INC @>0004(R4)', 0x05A4, 4)
    a.emit('SETO @PDLE', 0x0720, 'PDLE')
    a.branch(D300C_RING_LOOP)

    # Second byte of DLE escape: emit >10, clear PDLE, inc count, then fall into DEC R5 / JGT!
    a.label('RPDLE')
    a.emit('CLR @PDLE', 0x04E0, 'PDLE')
    a.emit('MOVB @DLEB,*R9+', 0xDE60, 'DLEB')
    a.emit('INC @>0004(R4)', 0x05A4, 4)
    a.branch(0x6064)  # DEC R5 ; JGT >604E

    # Normal (unescaped) single-byte copy
    a.label('RNORM')
    a.emit('MOVB *R7+,*R9+', 0xDE77)
    a.emit('INC @>0004(R4)', 0x05A4, 4)
    a.branch(0x6064)  # DEC R5 ; JGT >604E

    # --- Control & data words ---
    a.label('ENABLE')
    a.emit(f'DATA >{enable:04X}', enable)
    a.label('CB')
    a.emit(f'DATA >{cb:04X}', cb)
    a.label('ESCM')
    a.emit('DATA >0000', 0)
    a.label('PDLE')
    a.emit('DATA >0000', 0)
    a.label('DLEB')
    a.emit('DATA >1000', 0x1000)
    a.label('FOPEN')
    a.emit('BYTE >10,>4F,>0D,>0D', 0x104F, 0x0D0D)
    a.label('FCLOSE')
    a.emit('BYTE >10,>43,>0D,>0D,>10,>5A', 0x1043, 0x0D0D, 0x105A)
    a.label('FEOJ')
    a.emit('BYTE >10,>45', 0x1045)

    ext_bytes = a.finish()
    hooks = [
        {'address': D300C_DISP_OPEN,  'expected': '5f74', 'replacement': patch.word(a.labels['LPOPEN']).hex(), 'meaning': 'D300C OPEN >00 dispatch'},
        {'address': D300C_DISP_CLOSE, 'expected': '5f72', 'replacement': patch.word(a.labels['LPCLOS']).hex(), 'meaning': 'D300C CLOSE >01 dispatch'},
        {'address': D300C_DISP_WASC,  'expected': '5f5a', 'replacement': patch.word(a.labels['LPWRT']).hex(),  'meaning': 'D300C Write ASCII >0B dispatch'},
        {'address': D300C_DISP_WBIN,  'expected': '5f5a', 'replacement': patch.word(a.labels['LPWRT']).hex(),  'meaning': 'D300C Write Binary >0C dispatch'},
        {'address': D300C_DISP_WEOF,  'expected': '5f76', 'replacement': patch.word(a.labels['LPEOJ']).hex(),  'meaning': 'D300C Write EOF >0D dispatch'},
        # Replace >605E (DE77 05A4 0004 = 6 bytes) with B @RBYTE (0460 xxxx) + NOP (1000)
        {'address': D300C_RING_HOOK,  'expected': 'de7705a40004', 'replacement': '0460' + patch.word(a.labels['RBYTE']).hex() + '1000', 'meaning': 'D300C ring-buffer DLE escape hook'},
    ]
    return {
        'variant': 'D300C',
        'protocol': 'lp01-framed-eoj/1',
        'module_origin': D300C_ORIGIN,
        'module_length': D300C_LENGTH,
        'baseline': patch.load_fixtures()['modules']['D300C']['sha256'],
        'module_sha256': patch.load_fixtures()['modules']['D300C']['sha256'],
        'extension_base': base,
        'extension_length': len(ext_bytes),
        'extension_hex': ext_bytes.hex(),
        'extension_sha256': hashlib.sha256(ext_bytes).hexdigest(),
        'symbols': dict(a.labels),
        'hooks': hooks,
        'source': a.source(),
    }


def apply_d300c_option_a(orig_bytes: bytes, pkt: dict) -> bytes:
    """Apply hooks to D300C and append extension at >633E (contiguous)."""
    if pkt['extension_base'] != D300C_END:
        raise ValueError('contiguous D300C layout requires extension_base == >633E')
    patched = patch.apply_in_memory(orig_bytes, D300C_ORIGIN, pkt)
    return patched + bytes.fromhex(pkt['extension_hex'])


def build_worker_option_a(base=0x0C1E, enable=0, luno=0xFFFF):
    """Worker extension for live DX10 OQ$COPY where:
    - OQ$MGR assigns output LUNOs dynamically (LUNO == >FFFE wildcard, >FFFF disabled, 0..255 exact).
    - Live DX10 BS SEQ files signal EOF via Read ASCII error code >0030 at >0B04 (while device EOF
      signals status 0 with PRB byte 4 bit >2000 at >0A2A/>0AD2). Both set SEEN; any other read
      error (R0 != >0030) or input-close error sets INERR and suppresses EOJ.
    """
    a = patch.Asm(base, 'worker_option_a')
    a.label('START')
    a.emit('CLR @SEEN', 0x04E0, 'SEEN')
    a.emit('CLR @TRIED', 0x04E0, 'TRIED')
    a.emit('CLR @INERR', 0x04E0, 'INERR')
    a.branch(0x095A)
    a.label('FIRST')
    a.emit('MOVB @>0004(R1),R0', 0xD021, 4)
    a.emit('ANDI R0,>2000', 0x0240, 0x2000)
    a.jump('JEQ', 0x1300, 'MORE')
    a.emit('SETO @SEEN', 0x0720, 'SEEN')
    a.branch(0x0680)
    a.label('MORE')
    a.branch(0x0A34)
    a.label('LAST')
    a.emit('MOV @>08B4,R0', 0xC020, 0x08B4)
    a.jump('JNE', 0x1600, 'RETRY')
    a.emit('SETO @SEEN', 0x0720, 'SEEN')
    a.branch(0x0680)
    a.label('RETRY')
    a.branch(0x0AD8)
    a.label('RDERR')
    a.emit('CI R0,>0030', 0x0280, 0x0030)
    a.jump('JNE', 0x1600, 'RDBAD')
    a.emit('SETO @SEEN', 0x0720, 'SEEN')
    a.jump('JMP', 0x1000, 'RDDONE')
    a.label('RDBAD')
    a.emit('SETO @INERR', 0x0720, 'INERR')
    a.label('RDDONE')
    a.emit('SOC @>0624,@>0004(R9)', 0xEA60, 0x0624, 4)
    a.branch(0x0680)
    a.label('ICLOSE')
    a.emit('BL *R10', 0x069A)
    a.emit('DATA >0A0E,ICFAIL', 0x0A0E, 'ICFAIL')
    a.branch(0x0680)
    a.label('ICFAIL')
    a.emit('SETO @INERR', 0x0720, 'INERR')
    a.emit('SOC @>0624,@>0004(R9)', 0xEA60, 0x0624, 4)
    a.branch(0x0680)
    a.label('FINAL')
    a.emit('MOV @SEEN,R0', 0xC020, 'SEEN')
    a.jump('JEQ', 0x1300, 'CLOSE')
    a.emit('MOV @INERR,R0', 0xC020, 'INERR')
    a.jump('JNE', 0x1600, 'CLOSE')
    a.emit('MOV @ENABLE,R0', 0xC020, 'ENABLE')
    a.jump('JEQ', 0x1300, 'CLOSE')
    a.emit('MOV @>0004(R9),R0', 0xC029, 4)
    a.emit('ANDI R0,>1700', 0x0240, 0x1700)
    a.jump('JNE', 0x1600, 'CLOSE')
    a.emit('MOV @LUNO,R0', 0xC020, 'LUNO')
    a.emit('CI R0,>FFFE', 0x0280, 0xFFFE)
    a.jump('JEQ', 0x1300, 'LUNOOK')
    a.emit('CLR R0', 0x04C0)
    a.emit('MOVB @>0003(R2),R0', 0xD022, 3)
    a.emit('SRL R0,8', 0x0980)
    a.emit('C @LUNO,R0', 0x8020, 'LUNO')
    a.jump('JNE', 0x1600, 'CLOSE')
    a.label('LUNOOK')
    a.emit('MOV @TRIED,R0', 0xC020, 'TRIED')
    a.jump('JNE', 0x1600, 'CLOSE')
    a.emit('SETO @TRIED', 0x0720, 'TRIED')
    a.emit('MOVB @EOFOP,@>0002(R2)', 0xD8A0, 'EOFOP', 2)
    a.emit('BL *R10', 0x069A)
    a.emit('DATA >0C0A,EOFAIL', 0x0C0A, 'EOFAIL')
    a.branch('CLOSE')
    a.label('EOFAIL')
    a.emit('SOC @>0626,@>0004(R9)', 0xEA60, 0x0626, 4)
    a.label('CLOSE')
    a.branch(0x09E0)
    a.label('SEEN');   a.emit('DATA >0000', 0)
    a.label('TRIED');  a.emit('DATA >0000', 0)
    a.label('INERR');  a.emit('DATA >0000', 0)
    a.label('ENABLE'); a.emit(f'DATA >{enable:04X}', enable)
    a.label('LUNO');   a.emit(f'DATA >{luno:04X}', luno)
    a.label('EOFOP');  a.emit('DATA >0D00', 0x0D00)
    ext_bytes = a.finish()
    hooks = [
        {'address': 0x0934, 'expected': '095a', 'replacement': patch.word(a.labels['START']).hex()},
        {'address': 0x0946, 'expected': '0a0e', 'replacement': patch.word(a.labels['ICLOSE']).hex()},
        {'address': 0x094C, 'expected': '09e0', 'replacement': patch.word(a.labels['FINAL']).hex()},
        {'address': 0x0A28, 'expected': '0b04', 'replacement': patch.word(a.labels['RDERR']).hex()},
        {'address': 0x0A2A, 'expected': 'd0210004', 'replacement': '0460' + patch.word(a.labels['FIRST']).hex()},
        {'address': 0x0AC6, 'expected': '0b04', 'replacement': patch.word(a.labels['RDERR']).hex()},
        {'address': 0x0AD2, 'expected': 'c02008b4', 'replacement': '0460' + patch.word(a.labels['LAST']).hex()},
    ]
    return {
        'baseline': patch.load_fixtures()['modules']['OQCOPY']['sha256'],
        'extension_base': base,
        'extension_length': len(ext_bytes),
        'extension_hex': ext_bytes.hex(),
        'symbols': dict(a.labels),
        'hooks': hooks,
        'source': a.source(),
    }


if __name__ == '__main__':
    p = build_d300c_option_a()
    print(f"D300C Option A extension_base=>{p['extension_base']:04X} length={p['extension_length']} B (total D300C={D300C_LENGTH + p['extension_length']} B, fits_5_recs={D300C_LENGTH + p['extension_length'] <= 1280})")
