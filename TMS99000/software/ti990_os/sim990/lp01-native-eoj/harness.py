"""Instruction-executing offline harness. Supervisor I/O and transmission are stubs.
No boot, disk, network, CRU interrupt engine, or media installer is present.
"""
import ctypes as C
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import patch

ROOT=Path(__file__).resolve().parent
WS=ROOT.parents[2]
CPU_ROOT=Path(os.environ.get('EOJ_CPU_ROOT', str(WS/'co-scientist-outputs/Discuss - Build a full-sector DX10 installation-media experiment/CpuBoard/TMS99000')))
_lib=None
_build=None


def cpu_sources():
    return [CPU_ROOT/'src/tms99000.c', CPU_ROOT/'include/tms99000.h', CPU_ROOT/'include/ti990_rgb.h']


def library():
    global _lib,_build
    if _lib is not None:
        return _lib
    deps=patch.load_fixtures()['cpu_dependencies']
    for path in cpu_sources():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=deps[path.name]:
            raise RuntimeError('CPU dependency changed; review and repin: '+str(path))
    _build=tempfile.TemporaryDirectory(prefix='native-eoj-cpu-')
    so=Path(_build.name)/'cpu.so'
    san=['-fsanitize=undefined','-fno-sanitize-recover=all'] if os.environ.get('EOJ_UBSAN')=='1' else []
    subprocess.run([os.environ.get('CC','cc'),'-shared','-fPIC','-std=c99','-Wall','-Wextra','-Werror','-O1',
                    '-I'+str(CPU_ROOT/'include'),str(ROOT/'cpu_bridge.c'),str(CPU_ROOT/'src/tms99000.c'),*san,'-o',str(so)],check=True)
    lib=C.CDLL(str(so))
    lib.h_new.restype=C.c_void_p
    for n in ('h_free','h_mem','h_pc','h_step'):
        getattr(lib,n).argtypes=[C.c_void_p]
    lib.h_free.restype=None
    lib.h_mem.restype=C.POINTER(C.c_uint8)
    for n in ('h_setpc','h_setwp','h_setst'):
        getattr(lib,n).argtypes=[C.c_void_p,C.c_uint]
        getattr(lib,n).restype=None
    lib.h_reg.argtypes=[C.c_void_p,C.c_uint]
    lib.h_setreg.argtypes=[C.c_void_p,C.c_uint,C.c_uint]
    lib.h_setreg.restype=None
    _lib=lib
    return lib


class CPU:
    def __init__(self):
        self.lib=library();self.ptr=self.lib.h_new()
        if not self.ptr:raise MemoryError()
        self.m=self.lib.h_mem(self.ptr)
        self.steps=0
    def close(self):
        if self.ptr:self.lib.h_free(self.ptr);self.ptr=None
    def __del__(self):self.close()
    def put(self,at,b):
        if at<0 or at+len(b)>65536:raise ValueError('load outside memory')
        C.memmove(C.addressof(self.m.contents)+at,b,len(b))
    def get(self,at,n):return bytes(self.m[at:at+n])
    def rw(self,at):return self.m[at]*256+self.m[at+1]
    def ww(self,at,v):self.put(at,patch.word(v))
    def reg(self,n):return self.lib.h_reg(self.ptr,n)
    def setreg(self,n,v):self.lib.h_setreg(self.ptr,n,v)
    @property
    def pc(self):return self.lib.h_pc(self.ptr)
    @pc.setter
    def pc(self,v):self.lib.h_setpc(self.ptr,v)
    def wp(self,v):self.lib.h_setwp(self.ptr,v)
    def step(self):
        at=self.pc;op=self.rw(at)
        if not self.lib.h_step(self.ptr):raise RuntimeError(f'CPU trap at >{at:04X}, opcode >{op:04X}')
        self.steps+=1


class Driver:
    """Execute actual selected native/extension instructions up to the original
    common buffer-handoff entry. This is NOT a CRU/drain/interrupt-engine test."""
    def __init__(self,p,enabled=True,cb=0x3000):
        self.p=p;self.c=CPU();self.cb=cb
        f=patch.load_fixtures()['modules'][p['variant']];q=p['driver']
        self.origin=f['origin']
        self.c.put(f['origin'],patch.apply_in_memory(bytes.fromhex(f['hex']),f['origin'],q))
        self.c.put(q['extension_base'],bytes.fromhex(q['extension_hex']))
        self.c.wp(0x2000)
        self.c.ww(q['symbols']['ENABLE'],int(enabled))
        self.c.ww(q['symbols']['CB'],cb)
    def control(self,op,cb=None):
        c=self.c
        c.setreg(4,self.cb if cb is None else cb)
        c.setreg(5,0);c.setreg(7,self.origin+0x6a)
        c.pc=c.rw(self.origin+0x1e+2*op)
        for _ in range(200):
            if c.pc==self.origin+0x7a:
                return c.get(c.reg(7),c.reg(5))
            c.step()
        raise RuntimeError('driver failed to reach native buffer handoff')


class Session:
    def __init__(self,records=(),page=False,ansi=False,enabled=True,variant='VCONC',worker_base=0x9000,driver_base=0xa000,
                 flags=0,input_open_error=False,output_open_error=False,read_error=None,write_error=None,
                 input_close_error=False,marker_error=False,luno=0x42,target_luno=0x42,driver_enabled=True,stale=False,
                 patched=True,output_close_error=False,write_error_status=5):
        self.p=patch.build(worker_base,driver_base,variant)
        self.c=CPU();self.driver=Driver(self.p,driver_enabled)
        f=patch.load_fixtures()['modules'];w=self.p['worker']
        for n in ('BCA','OQCOPY'):
            b=bytes.fromhex(f[n]['hex'])
            if n=='OQCOPY' and patched:b=patch.apply_in_memory(b,f[n]['origin'],w)
            self.c.put(f[n]['origin'],b)
        self.c.put(w['extension_base'],bytes.fromhex(w['extension_hex']))
        self.c.ww(w['symbols']['ENABLE'],int(enabled));self.c.ww(w['symbols']['LUNO'],target_luno)
        for k in ('SEEN','TRIED'):self.c.ww(w['symbols'][k],0xffff if stale else 0)
        self.c.wp(0x0646);self.c.pc=0x0916
        self.c.setreg(8,(0x41<<8)|luno);self.c.setreg(9,0x05a0)
        self.c.put(0x05a6,bytes([0x41,luno]));self.c.ww(0x05a4,0x0800|flags|(0x40 if page else 0)|(0x80 if ansi else 0))
        self.records=list(records);self.reads=0;self.writes=0;self.calls=[];self.output=[];self.events=[];self.halted=False
        self.opts=locals().copy();self.trace=[]
    def svc(self):
        c=self.c;at=c.pc;op=c.rw(at)
        if op==0x2fc7: # worker initial get-bid stub; R8/R9 already supplied
            c.pc+=2;return
        if op==0x2fdb:prb=c.reg(11);advance=2
        elif op==0x2fe0:prb=c.rw(at+2);advance=4
        else:raise RuntimeError(f'unexpected supervisor instruction {at:04x}/{op:04x}')
        c.pc+=advance
        family=c.m[prb]
        if family==0x04:self.halted=True;return # native task termination
        if family==0x0e:return # timed activation stub, not printer Rewind
        if family==0x02:
            # Synthetic manager releases HOLD after a requested timed wait.
            c.ww(0x05a4,c.rw(0x05a4)&~0x0400)
            self.events.append(('manager_releases_hold',b''));return
        if family!=0:raise RuntimeError('unexpected supervisor family '+hex(family))
        sub=c.m[prb+2];is_input=prb==0x08c0
        if prb not in (0x08c0,0x08e8):raise RuntimeError('unexpected PRB')
        self.calls.append(('input' if is_input else 'output',sub));c.m[prb+1]=0
        if sub==0:
            c.ww(prb+6,0x01ff if is_input else 0x0002) # fixture file/LP properties, NOT discovery
            if self.opts['input_open_error' if is_input else 'output_open_error']:c.m[prb+1]=5
        elif sub==9 and is_input:
            i=self.reads;self.reads+=1
            c.m[prb+4]=0
            if self.opts['read_error']==i:c.m[prb+1]=5
            elif i<len(self.records):
                rec=self.records[i];c.put(c.rw(prb+6),rec);c.ww(prb+10,len(rec))
            else:c.m[prb+4]=0x20;c.ww(prb+10,0)
        elif sub==11 and not is_input:
            i=self.writes;self.writes+=1
            if self.opts['write_error']==i:c.m[prb+1]=self.opts['write_error_status']
            else:
                data=c.get(c.rw(prb+6),c.rw(prb+10));self.output.append(data);self.events.append(('data',data))
        elif sub==13 and not is_input:
            data=self.driver.control(13)
            if self.opts['marker_error']:
                # Simulate partial sink progress followed by an I/O error.
                self.output.append(data[:4]);self.events.append(('partial_marker',data[:4]));c.m[prb+1]=5
            else:self.output.append(data);self.events.append(('marker',data))
        elif sub==1:
            if is_input:
                if self.opts['input_close_error']:c.m[prb+1]=5
            else:
                data=self.driver.control(1);self.output.append(data);self.events.append(('close',data))
                if self.opts['output_close_error']:c.m[prb+1]=5
        else:raise RuntimeError(f'unexpected I/O {prb:04x}/{sub:02x}')
    def run(self,until=None,limit=100000):
        c=self.c
        for _ in range(limit):
            if self.halted or (until is not None and c.pc==until):return self
            self.trace.append(c.pc)
            op=c.rw(c.pc)
            if op&0xfc00==0x2c00:self.svc()
            else:c.step()
        raise RuntimeError(f'step limit at >{c.pc:04X}')
    def repeat_finalizer(self):
        c=self.c;self.halted=False
        c.setreg(13,0x0668);c.ww(0x0666,0xfefc);c.pc=self.p['worker']['symbols']['FINAL']
        self.run(until=0xff00)
    def marks(self):return self.calls.count(('output',13))
    def native(self):return b''.join(self.output)
