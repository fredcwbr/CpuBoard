"""Persistent Y2K transport/evidence. No image writes, signals, deletion or replay.
Frederico Carlos Wilhelms; TI, Dave Pitts/original contributors.
Academia Co-scientist/Academia.edu, GPT-6.1 Sol; remote headless Linux.
Forms/renderer derive from the project's tested native rehearsal; its Session
constructor, close/terminate behavior and disposable main are NOT used.
"""
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import socket
import stat
import subprocess
import termios
import time
from run_media_boot import Terminal


def need(ok, message):
    if not ok: raise RuntimeError(message)


def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def encoded(value): return (json.dumps(value, sort_keys=True, separators=(',', ':'))+'\n').encode()


def write_all(fd, data):
    while data:
        count=os.write(fd,data)
        need(count>0,'Zero-length evidence write')
        data=data[count:]


def syncdir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)


def new_bytes(path,data):
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try: write_all(fd,data); os.fsync(fd)
    finally: os.close(fd)
    syncdir(path.parent)


def new_json(path,value): new_bytes(path,encoded(value))


class Journal:
    """Exclusive append-only hash chain; pending is durable before any submission.
    No parser/resume/reset/truncate API. A completion means observed utility ACK,
    NOT an independently closed-media check; those have separate events.
    """
    def __init__(self,path):
        self.fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_APPEND|os.O_NOFOLLOW,0o600)
        syncdir(Path(path).parent)
        self.sequence=0;self.previous='0'*64;self.pending=None
    def event(self,kind,value):
        entry=dict(sequence=self.sequence,previous_sha256=self.previous,utc=utc(),kind=kind,value=value)
        data=encoded(entry);write_all(self.fd,data);os.fsync(self.fd)
        self.previous=hashlib.sha256(data).hexdigest();self.sequence+=1
    def perform(self,description,action):
        need(self.pending is None,'Prior operation pending; STOP, never replay')
        self.pending=description
        self.event('operation_pending',description)
        value=action()
        self.event('operation_acknowledged',dict(operation=description,observation=value))
        self.pending=None
        return value
    def close(self): os.fsync(self.fd);os.close(self.fd)


def opened_empty_printer(before,after):
    """fopen of this NEW empty printer may update timestamps, not identity.
    Never permits nonempty/replaced files or changed flags/mount/link/policy.
    """
    need(set(before)==set(after),'Private printer policy fields changed')
    for key in before:
        if key!='target_identity':need(before[key]==after[key],'Private printer policy changed: '+key)
    a=before['target_identity'];b=after['target_identity']
    need(set(a)==set(b) and a['bytes']==b['bytes']==0,'Private printer not empty/same shape')
    need(all(a[k]==b[k] for k in a if k not in ('mtime_ns','ctime_ns')),'Private printer identity changed')
    return True


def fdinfo(path):
    fields=dict(line.split(':',1) for line in Path(path).read_text().splitlines())
    return dict(flags=int(fields['flags'].strip(),8),mount_id=int(fields['mnt_id'].strip()))


def child_routes(process,exe,disk,spool,expected_mount_id,port):
    """Actual direct exec child's regular writable FDs and its listening socket.
    No child input is permitted before this succeeds. No root/process guess.
    """
    need(process.poll() is None,'Child exited before route proof')
    proc=Path('/proc')/str(process.pid)
    need(proc.stat().st_uid==os.getuid(),'Wrong child owner')
    exestat=Path(exe).stat();running=(proc/'exe').stat()
    need((exestat.st_dev,exestat.st_ino)==(running.st_dev,running.st_ino),'Wrong child executable')
    expected={}
    for name,path in [('candidate',disk),('printer',spool)]:
        s=Path(path).stat();expected[(s.st_dev,s.st_ino)]=name
    need(len(expected)==2,'Disk/printer alias')
    seen={};sockets=set();proof=[]
    for fd in (proc/'fd').iterdir():
        try:
            link=os.readlink(fd);s=fd.stat();info=fdinfo(proc/'fdinfo'/fd.name)
        except FileNotFoundError: continue
        if link.startswith('socket:['): sockets.add(link[8:-1])
        if not stat.S_ISREG(s.st_mode): continue
        key=(s.st_dev,s.st_ino);mode=info['flags']&os.O_ACCMODE
        if key in expected:
            role=expected[key]
            need(role not in seen and mode in (os.O_WRONLY,os.O_RDWR),'Missing/duplicate/wrong-mode '+role+' FD')
            need(not info['flags']&(os.O_SYNC|os.O_DSYNC|getattr(os,'O_DIRECT',0)),'Synchronous/direct child '+role+' FD')
            if role=='printer':need(info['mount_id']==expected_mount_id,'Actual printer FD on wrong mount')
            seen[role]=int(fd.name)
        else:need(mode==os.O_RDONLY,'Unexpected writable regular child FD: '+link)
        proof.append(dict(fd=int(fd.name),path=link,device=s.st_dev,inode=s.st_ino,**info))
    need(set(seen)=={'candidate','printer'},'Actual candidate/printer FD route missing')
    listeners=[]
    for line in (proc/'net/tcp').read_text().splitlines()[1:]:
        fields=line.split()
        if fields[3]=='0A' and int(fields[1].split(':')[1],16)==port:
            listeners.append(fields[9])
    need(len(listeners)==1 and listeners[0] in sockets,'Terminal listener not owned by direct child')
    need(process.poll() is None,'Child exited during route proof')
    return dict(pid=process.pid,roles=seen,regular_fds=proof,terminal_port=port,listener_inode=listeners[0])


def root_holders(paths,owner_pid):
    """Alpha fuser audit permits ONLY this coordinator's read-only disk lock FD.
    Source/primary may have no holders. Does not infer idle from diagnostics.
    """
    for index,path in enumerate(paths):
        result=subprocess.run(['/usr/bin/sudo','-n','--','/usr/bin/fuser',str(path)],
                              stdin=subprocess.DEVNULL,capture_output=True,timeout=40,env={'LC_ALL':'C','PATH':'/usr/bin:/bin'})
        if result.returncode==1:
            need(not result.stdout and not result.stderr,'Ambiguous fuser no-holder result')
            continue
        need(result.returncode==0 and result.stderr.strip()==(str(path)+':').encode(),
             'Holder audit diagnostic; preserve and review: '+(result.stdout+result.stderr).decode(errors='replace'))
        tokens=result.stdout.split()
        need(tokens and all(re.fullmatch(rb'[0-9]+',x) for x in tokens),'Malformed holder output')
        allowed={owner_pid} if index==0 else set()
        need({int(x) for x in tokens}<=allowed,'Other media holder; do not kill/retry')


class Session:
    """Owned direct-child PTY, separate VDT; durable high-level and raw IO logs.
    No disposable Session inheritance, script wrapper, terminate, kill or timeout
    cleanup. Object exists before spawn so startup failures retain child control.
    """
    def __init__(self,work,trace,journal,port):
        self.work=Path(work);self.trace=trace;self.journal=journal;self.port=port
        self.process=None;self.master=None;self.vdt=None;self.raw=bytearray();self.monitor=bytearray()
        self.term=Terminal();self.started=time.monotonic();self.field_retries=0
        self.route_checked=False;self.close_requested=False
    def record(self,kind,value):
        obj=dict(elapsed_seconds=round(time.monotonic()-self.started,6),utc=utc(),kind=kind)
        obj['hex' if isinstance(value,bytes) else 'value']=value.hex() if isinstance(value,bytes) else value
        self.trace.write(json.dumps(obj)+'\n');self.trace.flush()
    def launch(self,exe,rom,disk,private,verify,validate_attachments):
        self.master,slave=pty.openpty();os.set_blocking(self.master,False)
        oldmask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGINT,signal.SIGTERM,signal.SIGHUP})
        def child_setup():
            os.setsid();fcntl.ioctl(0,termios.TIOCSCTTY,0)
            signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
        try:
            self.process=subprocess.Popen([str(exe),'-m','10A','-s','512K','-r',str(rom),'-c','session.cfg'],
                cwd=self.work,stdin=slave,stdout=slave,stderr=slave,preexec_fn=child_setup)
        finally:
            os.close(slave)
            # Pending coordinator signals cannot fire before child ownership is
            # stored and the nonblocking master exists for STOP hold.
            signal.pthread_sigmask(signal.SIG_SETMASK,oldmask)
        self.journal.event('child_spawned',dict(pid=self.process.pid,cwd=str(self.work)))
        deadline=time.monotonic()+15;last='No route observation'
        # Observation-only waiting, NEVER startup input or process replacement.
        while time.monotonic()<deadline:
            self.pump(.1)
            need(self.process.poll() is None,'Child exited during startup')
            try:
                validate_attachments()
                proof=verify(self.process,exe,disk,private['target'],private['mount']['mount_id'],self.port)
            except (RuntimeError,FileNotFoundError) as error:last=str(error);continue
            self.journal.event('actual_child_fd_route_verified',proof)
            self.route_checked=True;break
        need(self.route_checked,'No child route proof: '+last)
        # Connect only after proving that the listener belongs to this child.
        self.vdt=socket.create_connection(('127.0.0.1',self.port),timeout=3)
        self.vdt.setblocking(False);self.pump(.3)
        validate_attachments()
        self.journal.event('actual_child_fd_route_reverified',verify(self.process,exe,disk,private['target'],private['mount']['mount_id'],self.port))
    def pump(self,seconds):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            readers=([self.master] if self.master is not None else [])+([self.vdt] if self.vdt is not None else [])
            ready,_,_=select.select(readers,[],[],min(.05,max(0,deadline-time.monotonic())))
            for reader in ready:
                try:data=os.read(reader,65536) if reader==self.master else reader.recv(65536)
                except (BlockingIOError,OSError):continue
                if not data:
                    if reader!=self.master:self.vdt.close();self.vdt=None
                    continue
                self.record('monitor_rx' if reader==self.master else 'terminal_rx',data)
                if reader==self.master:self.monitor.extend(data)
                else:self.raw.extend(data);self.term.feed(data)
    def send(self,data,monitor=False,delay=.18):
        need(self.route_checked,'Input forbidden before child FD route proof')
        self.record('monitor_tx' if monitor else 'terminal_tx',data)
        if monitor:
            # These commands are tiny; a partial/failed write is uncertain, STOP.
            need(os.write(self.master,data)==len(data),'Partial monitor write; no replay')
        else:
            need(self.vdt is not None,'Terminal disconnected')
            self.vdt.sendall(data)
        self.pump(delay)
    def wait_raw(self,predicate,offset=0,seconds=25):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if predicate(bytes(self.raw[offset:])):
                self.pump(.25);return bytes(self.raw[offset:])
            need(self.process.poll() is None,'Simulator exited during native operation')
            self.pump(.1)
        raise RuntimeError('Native output timeout; no replay:\n'+self.term.text())
    def labels(self):return re.findall(r'^\s*([A-Z][A-Z /?$#0-9()_-]*):',self.term.text(),re.M)
    def value(self,label):
        matches=re.findall(r'^\s*'+re.escape(label)+r':(.*)$',self.term.text(),re.M)
        need(len(matches)==1,'Missing/ambiguous field: '+label)
        return matches[0].strip()
    def field(self,label,value):
        need(len(value)<=47 and value.isascii() and not any(ord(c)<32 for c in value),'Unreviewed field')
        for attempt,pace in enumerate((.004,.015,.04)):
            self.send(b'\x1b[23~',delay=.06)
            deadline=time.monotonic()+3
            while self.value(label) and time.monotonic()<deadline:self.pump(.03)
            need(not self.value(label),'Native field did not clear')
            for char in value.encode('ascii'):self.send(bytes([char]),delay=pace)
            self.pump(.06)
            if self.value(label)==value:
                self.record('verified_field',dict(label=label,characters=len(value),attempt=attempt+1))
                self.send(b'\r',delay=.12);return
            self.field_retries+=1
        raise RuntimeError('Refuse submitting mismatched field: '+label)
    def checked_fields(self,values):
        deadline=time.monotonic()+5
        while len(self.labels())!=len(values) and time.monotonic()<deadline:self.pump(.05)
        labels=self.labels();need(len(labels)==len(values),'Unexpected form field count')
        for label,value in zip(labels,values):self.field(label,value)
    def command(self,code,title):
        for attempt in range(3):
            self.send(b'\x1b[20~',delay=.15)
            for char in code.encode('ascii'):self.send(bytes([char]),delay=.025)
            self.send(b'\r',delay=.2)
            deadline=time.monotonic()+1
            while time.monotonic()<deadline:
                if title in '\n'.join(self.term.text().splitlines()[:4]):return
                self.pump(.05)
        raise RuntimeError('Expected native form '+title)
    def clock(self,when):
        need(when.tzinfo is not None and 1976<=when.year<=2099,'Unreviewed host local clock')
        self.command('IDT','INITIALIZE DATE AND TIME')
        self.checked_fields([str(when.year),when.strftime('%b').upper(),str(when.day),str(when.hour),str(when.minute)])
        self.send(b'\x1b[20~',delay=.4);begin=len(self.raw)
        for c in b'SDT':self.send(bytes([c]),delay=.08)
        self.send(b'\r',delay=.4)
        text=f"{when.strftime('%A').upper()}, {when.strftime('%b').upper()} {when.day:02d}, {when.year} ({when.timetuple().tm_yday})".encode()
        def matches(raw):
            times=re.findall(rb'(?<![0-9])([0-9]{1,2}):\s*([0-9]{1,2}):\s*([0-9]{1,2})(?![0-9])',raw)
            return text in raw and any(int(h)==when.hour and int(m)==when.minute and 0<=int(s)<60 for h,m,s in times)
        self.wait_raw(matches,begin)
        self.journal.event('native_current_local_clock_verified',dict(host_local=when.isoformat(),sdt_calendar=text.decode()))
    def close(self):
        if self.process is not None and self.process.poll() is None:
            need(not self.close_requested,'Normal monitor close already requested; no replay')
            self.journal.event('normal_monitor_close_requested',dict(pid=self.process.pid))
            self.close_requested=True
            self.send(b'\x05',monitor=True,delay=.2);self.send(b'\nq\n',monitor=True,delay=.2)
            deadline=time.monotonic()+15
            while self.process.poll() is None and time.monotonic()<deadline:self.pump(.1)
            need(self.process.poll() is not None,'Child did not exit; hold for review, never terminate')
        need(self.process is not None and self.process.returncode==0,'Child closure not successful')
        self.pump(.1);self.trace.flush();os.fsync(self.trace.fileno())
        self.journal.event('normal_host_closure',dict(pid=self.process.pid,returncode=self.process.returncode,
                           guest_dismount_proven=False,verified_field_retries=self.field_retries))
        self.release()
    def release(self):
        need(self.process is None or self.process.poll() is not None,'Cannot release live child PTY')
        if self.vdt is not None:self.vdt.close();self.vdt=None
        if self.master is not None:os.close(self.master);self.master=None
    def hold(self):
        """STOP remains foreground while a child is alive; no implicit PTY HUP.
        Operator may request one normal monitor close; no native data/replay.
        """
        if self.process is None or self.process.poll() is not None:
            self.release();return
        print('STOP: child retained, no more guest input. Preserve all evidence.',flush=True)
        print('Type CLOSE-MONITOR once to request normal host monitor exit; this is NOT guest dismount.',flush=True)
        storage_failed=False
        while self.process.poll() is None:
            try:
                self.pump(.1)
                ready,_,_=select.select([0],[],[],.2)
                if not ready:continue
                line=os.read(0,256)
                if line.strip()==b'CLOSE-MONITOR' and not self.close_requested:
                    try:
                        self.journal.event('operator_requested_normal_close_after_STOP',dict(pid=self.process.pid))
                        self.record('operator_monitor_close',b'\x05\nq\n')
                    except Exception as error:
                        print('Evidence storage failed; explicit operator host-close request remains recorded on screen:',error,flush=True)
                    # Explicit operator authority is only for normal HOST close,
                    # including when storage/route proof failed; never boot/data.
                    self.close_requested=True
                    os.write(self.master,b'\x05')
                    try:self.pump(.3)
                    except Exception:pass
                    os.write(self.master,b'\nq\n')
                elif line:print('No input forwarded. Preserve state; no replay.',flush=True)
            except BaseException as error:
                if not storage_failed:
                    print('STOP hold remains active despite evidence/IO error:',error,flush=True)
                    storage_failed=True
                # Do not unwind a live child's PTY on logging/signal failure.
                # Disable only failed raw logging, never native safety checks.
                class Sink:
                    def write(self,value):pass
                    def flush(self):pass
                self.trace=Sink()
                time.sleep(.1)
        self.release()
