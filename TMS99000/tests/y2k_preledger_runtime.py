"""Unsealed SCI-readiness prototype for a separate ZERO-MPI continuation.
NOT an Alpha kit/launcher. No old source, transport or manifest is changed.
Retains stage15 complete-field guards; never replays a command/Enter on timeout.
Frederico Carlos Wilhelms; TI, Dave Pitts and original contributors;
Academia Co-scientist / Academia.edu, GPT-6.1 Sol, remote headless Linux.
"""
import re
import time
from run_media_boot import Terminal
from y2k_persistent_runtime import need
from y2k_recovery_runtime import Session as FieldSession

MENU_TITLE = 'SELECT ONE OF THE FOLLOWING COMMAND GROUPS'
HEADERS = ('T E X A S   I N S T R U M E N T S',
           'D X 1 0   S Y S T E M   3 . 7 . 0')
GROUPS = ('/DEV   - DEVICE OPERATIONS', '/FILE  - FILE OPERATIONS',
          '/PDEV  - PROGRAM DEVELOPMENT', '/SMAIN - DX10 MAINTENANCE',
          '/SOP   - DX10 OPERATION')
FORMS = {'SVS':'SHOW VOLUME STATUS', 'IDT':'INITIALIZE DATE AND TIME',
         'MPF':'MAP PROGRAM FILE', 'CFREL':'CREATE RELATIVE RECORD FILE',
         'CC':'COPY/CONCATENATE', 'MRF':'MODIFY RELATIVE TO FILE'}
ERRORS = ('VERIFICATION ERROR', 'VERIFICATION FAILED', 'CHECKSUM ERROR',
          'CHECKSUM FAILED', 'SVC ERROR', 'UNKNOWN COMMAND')


class AddressedTerminal(Terminal):
    """Do not mistake clipped CSI25 for the real row24 command cursor.

    Also require an explicit final cursor-address sequence for SCI readiness:
    a frame fragmented immediately after printing '[] ' is not a focus ACK.
    The old renderer/source remains untouched. Off-screen addresses stay
    conservatively invalid until a subsequent valid absolute address.
    """
    def __init__(self):
        super().__init__()
        self.address_valid = True
        self.address_explicit = False

    def feed(self, data):
        for byte in data:
            previous = self.esc
            super().feed(bytes([byte]))
            if previous.startswith('\x1b[') and 64 <= byte <= 126:
                self.address_explicit = False
                if byte in (ord('H'), ord('f')):
                    sequence = previous[2:]
                    if re.fullmatch(r'[0-9]*(?:;[0-9]*)?', sequence):
                        args = [int(x or 0) for x in sequence.split(';')]
                        row = args[0] or 1
                        col = (args[1] if len(args) > 1 else 1) or 1
                        self.address_valid = 1 <= row <= 24 and 1 <= col <= 80
                        self.address_explicit = self.address_valid
                    else:
                        self.address_valid = False
            elif not previous and (byte >= 32 or byte in (8, 9, 10, 13)):
                self.address_explicit = False
            elif previous == '\x1b' and byte != ord('['):
                # Unsupported save/restore/other ESC cannot prove SCI focus.
                self.address_valid = False
                self.address_explicit = False


class Session(FieldSession):
    """One F1, fresh root-menu focus, per-character echo, then ONE Enter.

    MPI is deliberately not in the whitelist. This class cannot be dropped
    into the consumed recovery driver and used to replay its code phase.
    """
    menu_timeout = 20
    echo_timeout = 5
    form_timeout = 25

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.term = AddressedTerminal()
        self.last_command_submit_offset = None

    def _observe(self):
        need(self.route_checked and self.process is not None and
             self.process.poll() is None, 'No live route-verified child; no SCI input')
        text = self.term.text()
        need(not any(error in text for error in ERRORS),
             'Native error during SCI observation; STOP, no replay')
        return text.splitlines()

    def _sci_value(self):
        lines = self._observe()
        if (self.term.esc or not self.term.address_valid or
                not self.term.address_explicit or len(lines) != 24):
            return None
        if tuple(line.strip() for line in lines[:2]) != HEADERS:
            return None
        if lines[5].strip() != MENU_TITLE:
            return None
        if tuple(line.strip() for line in lines[7:12]) != GROUPS:
            return None
        if [i for i, line in enumerate(lines) if line.startswith('[]')] != [23]:
            return None
        match = re.fullmatch(r'\[\](?: ([A-Z]{0,5}))?', lines[23])
        if match is None:
            return None
        value = match.group(1) or ''
        if (self.term.y, self.term.x) != (23, 3 + len(value)):
            return None
        return value

    def _await_sci(self, value, begin, timeout, *, fresh_menu=False):
        deadline = time.monotonic() + timeout
        while True:
            observed = self._sci_value()
            fresh = len(self.raw) > begin
            if fresh_menu:
                fresh = fresh and MENU_TITLE.encode() in self.raw[begin:]
            if fresh and observed == value:
                return
            need(time.monotonic() < deadline,
                 'SCI readiness/echo timeout for '+repr(value)+'; STOP, no replay')
            self.pump(.025)

    def submit_sci(self, code):
        need(code in {*FORMS, 'SDT'}, 'Unreviewed/forbidden SCI command; no input')
        self._observe()
        self.form_title = None
        self.active_labels = None
        begin = len(self.raw)
        self.send(b'\x1b[20~', delay=0)
        self._await_sci('', begin, self.menu_timeout, fresh_menu=True)
        prefix = ''
        for char in code:
            # Each preceding prefix must remain exact before the next key.
            need(self._sci_value() == prefix, 'SCI focus/prefix changed; no Enter')
            begin = len(self.raw)
            self.send(char.encode('ascii'), delay=0)
            prefix += char
            self._await_sci(prefix, begin, self.echo_timeout)
        need(self._sci_value() == code, 'SCI command echo changed; no Enter')
        self.record('verified_sci_command', dict(code=code, fresh_root_menu=True,
                    per_character_echo=True, explicit_cursor_verified=True,
                    enter_authorized=True, automatic_replay=False))
        self.last_command_submit_offset = len(self.raw)
        self.send(b'\r', delay=0)

    def command(self, code, title):
        need(FORMS.get(code) == title and code in FORMS,
             'Unreviewed SCI form/title; no input')
        self.submit_sci(code)
        deadline = time.monotonic() + self.form_timeout
        while True:
            lines = self._observe()
            top = '\n'.join(lines[:4])
            if (not self.term.esc and self.term.address_valid and
                    title in top and title.encode() in
                    self.raw[self.last_command_submit_offset:]):
                self.form_title = title
                return
            need(not any(other in top for other in
                         {'SIMULATE TASK', *FORMS.values()} - {title}),
                 'Wrong native form after ONE command submission; STOP, no replay')
            need(time.monotonic() < deadline,
                 'SCI form-selection timeout; STOP, no replay')
            self.pump(.025)

    def observed_field(self, label):
        if not self.term.address_valid:
            return None
        return super().observed_field(label)

    def clock(self, when):
        need(when.tzinfo is not None and 1976 <= when.year <= 2099,
             'Unreviewed host local clock')
        self.command('IDT', FORMS['IDT'])
        self.checked_fields([str(when.year), when.strftime('%b').upper(),
                             str(when.day), str(when.hour), str(when.minute)])
        self.submit_sci('SDT')
        begin = self.last_command_submit_offset
        calendar = (f"{when.strftime('%A').upper()}, {when.strftime('%b').upper()} "
                    f"{when.day:02d}, {when.year} ({when.timetuple().tm_yday})").encode()

        def matches(raw):
            top = '\n'.join(self._observe()[:4])
            need(not any(title in top for title in {'SIMULATE TASK', *FORMS.values()}),
                 'Wrong native form during SDT; STOP, no replay')
            times = re.findall(rb'(?<![0-9])([0-9]{1,2}):\s*([0-9]{1,2}):\s*([0-9]{1,2})(?![0-9])', raw)
            return calendar in raw and any(int(h) == when.hour and int(m) == when.minute
                    and 0 <= int(s) < 60 for h, m, s in times)

        self.wait_raw(matches, begin)
        self.journal.event('native_current_local_clock_verified', dict(
            host_local=when.isoformat(), sdt_calendar=calendar.decode(),
            fresh_sci_and_each_command_character_verified=True))
