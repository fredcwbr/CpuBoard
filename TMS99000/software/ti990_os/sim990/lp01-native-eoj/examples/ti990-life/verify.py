#!/usr/bin/env python3
"""Narrow source-execution checks, NOT a TI interpreter/compiler/emulator.

Executes only the constructs used by these two sources, in memory; file I/O
and TI task services are modeled. Run here: python3 -B verify.py
Optional export: python3 -B verify.py --expected expected-500x133.txt
AI assistance: Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
"""
import argparse
import ast
import hashlib
import itertools
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def arithmetic(text, names):
    """Evaluate arithmetic via a small allowlisted AST, with no Python eval."""
    tree = ast.parse(text, mode="eval")
    def visit(n):
        if isinstance(n, ast.Expression): return visit(n.body)
        if isinstance(n, ast.Constant): return n.value
        if isinstance(n, ast.Name): return names[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -visit(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div): return a / b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            args = [visit(a) for a in n.args]
            if n.func.id == "INT": return int(args[0])
            assert len(args) == 1 and int(args[0]) == args[0]
            index = int(args[0])
            array = names[n.func.id]
            assert 0 <= index < len(array), (n.func.id, index)
            assert array[index] is not None, ("uninitialized read", n.func.id, index)
            return array[index]
        raise AssertionError(("unsupported arithmetic", ast.dump(n)))
    return visit(tree)


def compare(a, op, b):
    return {"=": a == b, "NOT =": a != b, "<": a < b,
            ">": a > b, ">=": a >= b, "<=": a <= b}[op]


class BasicSource:
    """Minimal executor for the checked-in numbered BASIC source only."""
    def __init__(self, text):
        lines = [line.split(" ", 1) for line in text.splitlines()]
        numbers = [int(n) for n, _ in lines]
        assert numbers == sorted(set(numbers))
        self.lines = [s for _, s in lines]
        self.labels = {int(n): i for i, (n, _) in enumerate(lines)}
        self.names = {}
        self.rows = []
        self.opened = False
        self.message = None
        self.loops = []
        self.pc = 0

    def expr(self, text):
        return arithmetic(text.replace("$", "_STR").replace("&", "+"), self.names)

    def run(self):
        for _ in range(5_000_000):
            s = self.lines[self.pc]
            self.pc += 1
            if s.startswith("REM ") or s == "REM": continue
            if s.startswith("ON ERROR "):
                assert int(s.split()[-1]) in self.labels
                continue  # Error dispatch is a TI runtime integration check.
            if s.startswith("DIM "):
                for name, upper in re.findall(r"([A-Z]+)\((\d+)\)", s):
                    self.names[name] = [None] * (int(upper) + 1)
                continue
            if s.startswith("LET "):
                target, expr = s[4:].split("=", 1)
                value = self.expr(expr)
                m = re.fullmatch(r"([A-Z]+)\((.+)\)", target)
                if m:
                    index = int(self.expr(m[2]))
                    assert 0 <= index < len(self.names[m[1]])
                    self.names[m[1]][index] = value
                else: self.names[target.replace("$", "_STR")] = value
                continue
            m = re.fullmatch(r"FOR ([A-Z]+)=(.+) TO (.+)", s)
            if m:
                name, start, stop = m.groups()
                self.names[name] = self.expr(start)
                self.loops.append((name, self.expr(stop), self.pc))
                assert self.names[name] <= self.loops[-1][1]
                continue
            if s.startswith("NEXT "):
                name, stop, start_pc = self.loops[-1]
                assert name == s[5:]
                self.names[name] += 1
                if self.names[name] <= stop: self.pc = start_pc
                else: self.loops.pop()
                continue
            if s.startswith("GOTO "):
                self.pc = self.labels[int(s[5:])]
                continue
            m = re.fullmatch(r"IF (.+?)(>=|<=|=|<|>)(.+?) THEN (\d+)", s)
            if m:
                if compare(self.expr(m[1]), m[2], self.expr(m[3])):
                    self.pc = self.labels[int(m[4])]
                continue
            if s.startswith("OPEN #1:"):
                assert not self.opened
                assert "VARIABLE 134" in s and s.endswith(",OUTPUT")
                self.opened = True
                continue
            if s.startswith("PRINT #1:"):
                assert self.opened
                self.rows.append(self.expr(s.split(":", 1)[1]))
                continue
            if s == "CLOSE #1":
                assert self.opened
                self.opened = False
                continue
            if s.startswith("BYE "):
                self.message = self.expr(s[4:])
                return self.rows
            if s == "END": return self.rows
            raise AssertionError(("unsupported BASIC", s))
        raise AssertionError("BASIC step limit")


OPERAND = r'(?:"[^"]*"|[A-Z][A-Z0-9-]*(?:\([A-Z0-9-]+\))?|\d+)'


class CobolSource:
    """Subset execution of actual PROCEDURE DIVISION, not COBOL compilation."""
    def __init__(self, text, io_fault=None):
        self.names = {"REPORT_STATUS": "00"}
        self.arrays = {}
        self.report = None
        self.rows = []
        self.displays = []
        self.io_fault = io_fault
        self.opened = False
        data = text.split("PROCEDURE DIVISION.")[0]
        for name, size in re.findall(r"03 ([A-Z-]+) PIC [9X] OCCURS (\d+) TIMES", data):
            self.arrays[name.replace("-", "_")] = [None] * (int(size) + 1)
        assert len(self.arrays["REPORT_CELL"]) == 134
        assert re.search(r'03 FILLER PIC X\.', data)
        self.paragraphs = {}
        current = None
        pending = ""
        in_proc = False
        for line in text.splitlines():
            if line[6:7] == "*": continue
            raw = line[7:72]
            s = raw.strip()
            if s == "PROCEDURE DIVISION.":
                in_proc = True
                continue
            if not in_proc: continue
            if raw and not raw.startswith(" "):
                assert not pending
                current = s.removesuffix(".")
                self.paragraphs[current] = []
                continue
            pending = (pending + " " + s).strip()
            if pending.endswith("."):
                self.paragraphs[current].append(pending[:-1])
                pending = ""
        assert not pending

    def expr(self, text):
        names = self.names | self.arrays
        transformed = re.sub(r'"[^"]*"|[A-Z][A-Z0-9-]*',
                             lambda m: m[0] if m[0].startswith('"')
                             else m[0].replace("-", "_"), text)
        return arithmetic(transformed, names)

    def put(self, target, value):
        if target == "REPORT-RECORD":
            assert value == " "
            self.report = " "
            self.arrays["REPORT_CELL"] = [None] + [" "] * 133
            return
        m = re.fullmatch(r"([A-Z-]+)\((.+)\)", target)
        if m:
            a = self.arrays[m[1].replace("-", "_")]
            i = int(self.expr(m[2]))
            assert 1 <= i < len(a), (target, i)
            a[i] = value
        else:
            assert -32768 <= value <= 32767 if isinstance(value, (int, float)) else True
            self.names[target.replace("-", "_")] = value

    def status(self, phase):
        self.names["REPORT_STATUS"] = "30" if self.io_fault == phase else "00"

    def statement(self, s):
        if s.startswith("MOVE "):
            expr, target = s[5:].split(" TO ", 1)
            self.put(target, " " if expr == "SPACES" else self.expr(expr))
        elif s.startswith("COMPUTE "):
            target, expr = s[8:].split(" = ", 1)
            self.put(target, int(self.expr(expr)))
        elif s.startswith("ADD "):
            expr, target = s[4:].split(" TO ", 1)
            self.put(target, self.expr(target) + self.expr(expr))
        elif s.startswith("DIVIDE "):
            m = re.fullmatch(r"DIVIDE (.+) BY (.+) GIVING ([A-Z-]+)(?: REMAINDER ([A-Z-]+))?", s)
            assert m, s
            q, r = divmod(self.expr(m[1]), self.expr(m[2]))
            self.put(m[3], q)
            if m[4]:
                self.put(m[4], r)
        elif s.startswith("IF "):
            m = re.fullmatch(rf"IF ({OPERAND}) (NOT =|=|<|>) ({OPERAND}) (.+)", s)
            assert m, s
            action = m[4].split(" ELSE ", 1)
            if compare(self.expr(m[1]), m[2], self.expr(m[3])):
                self.statement(action[0])
            elif len(action) == 2: self.statement(action[1])
        elif s.startswith("PERFORM "):
            m = re.fullmatch(r"PERFORM ([A-Z-]+)(?: (\d+) TIMES| VARYING ([A-Z]+) FROM (\d+) BY (\d+) UNTIL ([A-Z]+) > (\d+))?", s)
            assert m, s
            if m[3]:
                assert m[3] == m[6]
                self.put(m[3], int(m[4]))
                while self.expr(m[3]) <= int(m[7]):
                    self.paragraph(m[1])
                    self.put(m[3], self.expr(m[3]) + int(m[5]))
            else:
                for _ in range(int(m[2] or 1)): self.paragraph(m[1])
        elif s == "OPEN OUTPUT REPORT-FILE":
            self.opened = True
            self.status("open")
        elif s == "WRITE REPORT-RECORD":
            assert self.opened and self.report == " "
            self.status("write")
            if self.names["REPORT_STATUS"] == "00":
                self.rows.append("".join(self.arrays["REPORT_CELL"][1:]) + " ")
        elif s == "CLOSE REPORT-FILE":
            assert self.opened
            self.opened = False
            self.status("close")
        elif s == "GO TO IO-ERROR":
            self.paragraph("IO-ERROR")
        elif s.startswith("DISPLAY "):
            self.displays.append(s)
        elif s == "STOP RUN": raise StopIteration
        else: raise AssertionError(("unsupported COBOL", s))

    def paragraph(self, name):
        for s in self.paragraphs[name]: self.statement(s)

    def run(self):
        try: self.paragraph("MAIN-PROG")
        except StopIteration: pass
        else: raise AssertionError("COBOL did not STOP RUN")
        return self.rows


def reference(seed=73, width=133, cycles=500):
    current = []
    for _ in range(width):
        seed = (seed * 5 + 1) % 1024
        current.append(int(seed < 512))
    rows = []
    for _ in range(cycles):
        padded = [0, 0] + current + [0, 0]
        current = [int(sum(padded[i+j] for j in (-2, -1, 1, 2))
                       in ({2, 4} if padded[i] else {2, 3}))
                   for i in range(2, width + 2)]
        rows.append("".join("*" if cell else " " for cell in current))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path)
    parser.add_argument("--check-report", type=Path,
                        help="Compare a decoded ASCII/LF or CRLF report; not raw DX10 or LP01 bytes")
    args = parser.parse_args()
    bas = (ROOT / "LIFE133.bas").read_text()
    cob = (ROOT / "LIFE133.cob").read_text()
    assert all("\t" not in s and len(s) <= 80 for s in bas.splitlines())
    assert all("\t" not in s and len(s) <= 72 and s[:6] == "      "
               for s in cob.splitlines())
    print("PASS: BASIC <=80 columns; COBOL fixed format <=72; no tabs")
    b = BasicSource(bas)
    b_rows = b.run()
    c = CobolSource(cob)
    c_rows = c.run()
    expected = reference()
    assert len(expected) == 500
    assert all(len(s) == 134 and s[-1] == " " for s in b_rows + c_rows)
    assert [s[:-1] for s in b_rows] == expected
    assert [s[:-1] for s in c_rows] == expected
    assert not b.opened and b.message.startswith("LIFEB COMPLETE")
    assert not c.opened and not c.displays
    assert c.names["GENERATION"] == 500
    for runner, arrays in [(b, ["X", "Y"]), (c, ["CURRENT_CELL", "NEXT_CELL"])]:
        env = runner.names if runner is b else runner.arrays
        assert all(env[a][i] == 0 for a in arrays for i in (1, 2, 136, 137))
    print("PASS: actual-source subset execution: BASIC == COBOL == independent reference")
    print("PASS: exactly 500 updates/rows, 133 cells + 1 blank native-record pad")
    print("PASS: fixed-dead guards preserved; output closed; normal termination reached")
    # Exercise each actual source's transition section for all binary windows.
    for window in itertools.product((0, 1), repeat=5):
        n = sum(window[j] for j in (0, 1, 3, 4))
        wanted = int(n in ({2, 4} if window[2] else {2, 3}))
        cb = CobolSource(cob)
        cb.arrays["CURRENT_CELL"][1:6] = window
        cb.names["I"] = 3
        cb.paragraph("EVOLVE-CELL")
        assert cb.arrays["NEXT_CELL"][3] == wanted
        # Execute one BASIC iteration starting at its neighbor-count line.
        bb = BasicSource(bas)
        bb.names = {"X": [0] + list(window), "Y": [0] * 6, "I": 3}
        bb.pc = bb.labels[230]
        bb.lines = bb.lines[:]
        bb.lines[bb.labels[350]] = 'BYE "CELL TEST"'
        bb.run()
        assert bb.names["Y"][3] == wanted
    print("PASS: 32/32 neighborhoods through BOTH source transition sections")
    for phase in ("open", "write", "close"):
        bad = CobolSource(cob, io_fault=phase)
        bad.run()
        assert len(bad.displays) == 2
        assert bad.names["REPORT_STATUS"] == "30"
    print("PASS: modeled COBOL open/write/close faults take failure path, without ACCEPT")
    assert "ACCEPT " not in cob and "INPUT " not in bas
    for script in ("RUNBASIC.sci", "RUNCOBOL.sci"):
        s = (ROOT / script).read_text()
        assert s.endswith(".STOP\n") and ".QBID" not in s
        assert all(len(line) <= 80 for line in s.splitlines())
    print("PASS: SCI wrappers explicitly terminate and use synchronous .BID")
    payload = ("\n".join(expected) + "\n").encode("ascii")
    print("Reference: 67000 bytes (LF export); SHA256 " + hashlib.sha256(payload).hexdigest())
    print("LIMIT: custom subset executors; NO native TI syntax, runtime, batch or printer validation")
    if args.check_report:
        decoded = args.check_report.read_bytes().decode("ascii").replace("\r\n", "\n")
        assert decoded.endswith("\n"), "Report must end in a line terminator"
        rows = decoded[:-1].split("\n")
        assert len(rows) == 500, "Expected exactly 500 decoded data records"
        normalized = []
        for number, row in enumerate(rows, 1):
            if len(row) == 134 and row[-1] == " ": row = row[:-1]
            assert len(row) == 133, ("wrong row width", number, len(row))
            assert row == expected[number-1], ("generation mismatch", number)
            normalized.append(row)
        print("PASS: decoded candidate report exactly matches all 500 reference rows")
    if args.expected:
        # Deliberately refuse an existing path; test reruns must not destroy evidence.
        with args.expected.open("xb") as out: out.write(payload)
        print("Wrote " + str(args.expected))


if __name__ == "__main__":
    main()
