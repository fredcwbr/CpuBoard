"""Recovery-only bounded form readiness over the unchanged stage14 transport.
No disk writes/replays/termination APIs. Old kit/runtime remain untouched.
Frederico Carlos Wilhelms;TI,Dave Pitts/original contributors;
Academia Co-scientist/Academia.edu,GPT-6.1 Sol,remote headless Linux.
"""
import re
import time
from y2k_persistent_runtime import *
from y2k_persistent_runtime import Session as OriginalSession

ANY=object()


class Session(OriginalSession):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.form_title=None;self.active_labels=None

    def command(self,code,title):
        self.form_title=title;self.active_labels=None
        super().command(code,title)

    def observed_field(self,label):
        """None means incomplete/not-ready; never invents an empty value.
        Complete field set, exact title, completed ANSI sequence and actual
        cursor row distinguish an editable field from a repaint in progress.
        """
        text=self.term.text()
        need(not any(token in text for token in ('VERIFICATION ERROR','VERIFICATION FAILED','CHECKSUM ERROR','CHECKSUM FAILED','SVC ERROR','UNKNOWN COMMAND')),
             'Native error while observing form; STOP, no replay')
        if self.term.esc or not self.form_title or self.form_title not in '\n'.join(text.splitlines()[:4]):return None
        if self.active_labels is None or self.labels()!=self.active_labels:return None
        matches=[(i,line) for i,line in enumerate(text.splitlines()) if re.match(r'^\s*'+re.escape(label)+r':',line)]
        if len(matches)!=1:return None
        row,line=matches[0]
        if self.term.y!=row:return None
        return line.split(':',1)[1].strip(),row,line.index(':')+2

    def await_field(self,label,desired=ANY,timeout=5):
        deadline=time.monotonic()+timeout;last=None
        while True:
            found=self.observed_field(label)
            if found is not None:
                value,row,start=found;last=value
                if desired is ANY:return value
                if value==desired and self.term.x==start+len(desired):return value
            if time.monotonic()>=deadline:
                # A persistent missing/duplicate/wrong-form/cursor condition
                # is not a recoverable mismatch and cannot trigger new input.
                final=self.observed_field(label)
                need(final is not None and self.term.x==final[2]+len(final[0]),
                     'Form/field/cursor readiness timeout: '+label+'; STOP, no replay')
                return final[0]
            self.pump(.025)

    def field(self,label,value):
        need(len(value)<=47 and value.isascii() and not any(ord(c)<32 for c in value),'Unreviewed field')
        for attempt,pace in enumerate((.004,.015,.04)):
            self.await_field(label)
            self.send(b'\x1b[23~',delay=.06)
            need(self.await_field(label,'')=='','Native field did not clear')
            for char in value.encode('ascii'):self.send(bytes([char]),delay=pace)
            if self.await_field(label,value,timeout=2)==value:
                self.record('verified_field',dict(label=label,characters=len(value),attempt=attempt+1,
                    complete_form_and_cursor_verified=True))
                self.last_submit_offset=len(self.raw)
                self.send(b'\r',delay=.12);return
            self.field_retries+=1
        raise RuntimeError('Refuse submitting mismatched field: '+label)

    def checked_fields(self,values):
        deadline=time.monotonic()+5
        while True:
            labels=self.labels()
            if not self.term.esc and len(labels)==len(values) and len(set(labels))==len(labels):break
            need(time.monotonic()<deadline,'Unexpected/incomplete/ambiguous form field set')
            self.pump(.025)
        self.active_labels=labels
        for label,value in zip(labels,values):self.field(label,value)
