"""HL7 v2-style parser: delimiters from MSH, segments, escapes, batches, MLLP framing."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

VT, FS = 0x0B, 0x1C
HEADERS = ("MSH", "FHS", "BHS")
_SPLIT = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Delimiters:
    field: str = "|"
    component: str = "^"
    repetition: str = "~"
    escape: str = "\\"
    subcomponent: str = "&"
    truncation: str = ""

    @property
    def encoding(self) -> str:
        return (self.component + self.repetition + self.escape + self.subcomponent
                + self.truncation)

    def problems(self) -> list[str]:
        chars = [self.field, self.component, self.repetition, self.escape, self.subcomponent]
        chars += [self.truncation] if self.truncation else []
        out = []
        if len(set(chars)) != len(chars):
            out.append("delimiters are not all different")
        if any(c.isalnum() or c.isspace() for c in chars):
            out.append("a delimiter is a letter, digit or space")
        return out


def detect_delimiters(line: str) -> tuple[Delimiters, list[str]]:
    """Delimiters from a header line (MSH, FHS or BHS) and a list of problems found."""
    if len(line) < 4:
        return Delimiters(), ["no field separator after the segment name"]
    fs = line[3]
    enc = line[4:].split(fs, 1)[0]
    problems = []
    # v2.7 and later may add a fifth encoding character, the truncation character.
    if len(enc) not in (4, 5):
        problems.append(f"encoding characters must be 4 (or 5 with truncation), found {len(enc)}")
    base = Delimiters()
    pad = (enc + base.encoding[len(enc):])[:4]
    d = Delimiters(fs, pad[0], pad[1], pad[2], pad[3], enc[4] if len(enc) == 5 else "")
    return d, problems + d.problems()


def unescape(text: str, d: Delimiters) -> str:
    """Resolve escape sequences. Sequences that do not parse are kept as written."""
    if d.escape not in text:
        return text
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c != d.escape:
            out.append(c)
            i += 1
            continue
        j = text.find(d.escape, i + 1)
        if j < 0:
            out.append(text[i:])
            break
        val = _sequence(text[i + 1:j], d)
        out.append(text[i:j + 1] if val is None else val)
        i = j + 1
    return "".join(out)


def _sequence(seq: str, d: Delimiters) -> str | None:
    table = {"F": d.field, "S": d.component, "T": d.subcomponent, "R": d.repetition,
             "E": d.escape}
    if seq in table:
        return table[seq]
    if seq == "P" and d.truncation:
        return d.truncation
    if seq[:1] == "X" and len(seq) > 1 and len(seq) % 2 == 1:
        try:
            raw = bytes.fromhex(seq[1:])
        except ValueError:
            return None
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("latin-1")
    if seq == ".br":
        return "\n"
    if seq in ("H", "N") or seq[:1] in (".", "C", "M", "Z"):
        return ""
    return None


def bad_escapes(text: str, d: Delimiters) -> list[str]:
    """Escape sequences in text that do not parse, such as an unterminated backslash."""
    out: list[str] = []
    i = 0
    while (i := text.find(d.escape, i)) >= 0:
        j = text.find(d.escape, i + 1)
        if j < 0:
            out.append(text[i:])
            break
        if _sequence(text[i + 1:j], d) is None:
            out.append(text[i:j + 1])
        i = j + 1
    return out


def escape(text: str, d: Delimiters) -> str:
    """Inverse of unescape for plain text: delimiters and line breaks become sequences."""
    table = {d.escape: "E", d.field: "F", d.component: "S", d.repetition: "R",
             d.subcomponent: "T"}
    out = []
    for c in text:
        if c in table:
            out.append(f"{d.escape}{table[c]}{d.escape}")
        elif c in "\r\n":
            out.append(f"{d.escape}X{ord(c):02X}{d.escape}")
        else:
            out.append(c)
    return "".join(out)


@dataclass
class Segment:
    """One segment. Field n is fields[n-1]; for MSH, FHS and BHS field 1 is the separator."""

    name: str
    fields: list[str]
    delims: Delimiters = field(default_factory=Delimiters)
    index: int = 0

    @property
    def is_header(self) -> bool:
        return self.name in HEADERS

    def raw(self, n: int) -> str:
        return self.fields[n - 1] if 1 <= n <= len(self.fields) else ""

    def reps(self, n: int) -> list[str]:
        raw = self.raw(n)
        if self.is_header and n in (1, 2):
            return [raw]
        return raw.split(self.delims.repetition)

    def components(self, n: int, rep: int = 0) -> list[str]:
        reps = self.reps(n)
        if rep >= len(reps):
            return [""]
        if self.is_header and n in (1, 2):
            return reps
        return reps[rep].split(self.delims.component)

    def get(self, n: int, comp: int = 1, sub: int = 0, rep: int = 0) -> str:
        """Unescaped text of one piece: field n, repetition rep, component comp (1-based)."""
        comps = self.components(n, rep)
        if comp > len(comps):
            return ""
        piece = comps[comp - 1]
        if sub:
            subs = piece.split(self.delims.subcomponent)
            piece = subs[sub - 1] if sub <= len(subs) else ""
        return unescape(piece, self.delims)

    def encode(self) -> str:
        fs = self.delims.field
        if self.is_header:
            return self.name + (fs + fs.join(self.fields[1:]) if self.fields else "")
        return self.name + (fs + fs.join(self.fields) if self.fields else "")


def parse_segment(line: str, d: Delimiters, index: int = 0) -> Segment:
    parts = line.split(d.field)
    name, rest = parts[0], parts[1:]
    if name in HEADERS and len(parts) > 1:
        rest = [d.field] + rest
    return Segment(name, rest, d, index)


@dataclass
class Message:
    segments: list[Segment]
    delims: Delimiters = field(default_factory=Delimiters)
    problems: list[str] = field(default_factory=list)
    number: int = 0

    @property
    def msh(self) -> Segment | None:
        return self.segments[0] if self.segments and self.segments[0].name == "MSH" else None

    @property
    def has_msh(self) -> bool:
        return self.msh is not None

    @property
    def usable(self) -> bool:
        return self.has_msh and not self.problems

    @property
    def control_id(self) -> str:
        return self.msh.get(10) if self.msh else ""

    @property
    def type_key(self) -> str:
        if not self.msh:
            return ""
        a, b = self.msh.get(9, 1), self.msh.get(9, 2)
        return f"{a}^{b}" if b else a

    @property
    def type_label(self) -> str:
        """Type for counting and display. MSH-9 cannot be read when the delimiters are unusable."""
        if not self.msh:
            return "(no MSH)"
        if self.problems:
            return "(unusable delimiters)"
        return self.type_key or "(empty)"

    def find(self, name: str) -> list[Segment]:
        return [s for s in self.segments if s.name == name]

    def first(self, name: str) -> Segment | None:
        return next((s for s in self.segments if s.name == name), None)

    def encode(self, terminator: str = "\r") -> str:
        return "".join(s.encode() + terminator for s in self.segments)


@dataclass
class Batch:
    header: Segment | None = None
    trailer: Segment | None = None
    messages: list[Message] = field(default_factory=list)


@dataclass
class HL7File:
    header: Segment | None = None
    trailer: Segment | None = None
    batches: list[Batch] = field(default_factory=list)
    framed: bool = False

    @property
    def messages(self) -> list[Message]:
        return [m for b in self.batches for m in b.messages]

    @property
    def segment_count(self) -> int:
        n = sum(len(m.segments) for m in self.messages)
        n += sum((b.header is not None) + (b.trailer is not None) for b in self.batches)
        return n + (self.header is not None) + (self.trailer is not None)

    def encode(self, terminator: str = "\r") -> str:
        out = []
        if self.header:
            out.append(self.header.encode() + terminator)
        for b in self.batches:
            if b.header:
                out.append(b.header.encode() + terminator)
            out.extend(m.encode(terminator) for m in b.messages)
            if b.trailer:
                out.append(b.trailer.encode() + terminator)
        if self.trailer:
            out.append(self.trailer.encode() + terminator)
        return "".join(out)


def decode_bytes(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def unframe(data: bytes) -> tuple[str, bool]:
    """Strip MLLP framing (0x0B ... 0x1C 0x0D). Several frames become one CR-joined text."""
    if VT not in data:
        return decode_bytes(data), False
    frames = []
    pos = 0
    while (start := data.find(bytes([VT]), pos)) >= 0:
        end = data.find(bytes([FS]), start + 1)
        stop = len(data) if end < 0 else end
        frames.append(decode_bytes(data[start + 1:stop]))
        pos = stop + 1
    return "\r".join(frames), True


def split_lines(text: str) -> list[str]:
    return [s for s in _SPLIT.split(text) if s.strip()]


def parse_message(text: str, number: int = 1) -> Message:
    """Parse one message (no batch segments). Raises ValueError when there is no segment."""
    f = parse_file(text)
    msgs = f.messages
    if not msgs:
        raise ValueError("no segments found")
    msgs[0].number = number
    return msgs[0]


def parse_file(data: bytes | str) -> HL7File:
    if isinstance(data, bytes):
        text, framed = unframe(data)
    else:
        text, framed = data.replace("\x0b", "").replace("\x1c", ""), False
    out = HL7File(framed=framed)
    ctx = Delimiters()
    batch: Batch | None = None
    implicit: Batch | None = None
    msg: Message | None = None
    count = 0

    def target() -> Batch:
        nonlocal implicit
        if batch is not None:
            return batch
        if implicit is None:
            implicit = Batch()
            out.batches.append(implicit)
        return implicit

    for line in split_lines(text):
        tag = line[:3]
        if tag == "FHS":
            ctx = detect_delimiters(line)[0]
            out.header = parse_segment(line, ctx, 1)
            msg = None
        elif tag == "BHS":
            d = detect_delimiters(line)[0]
            batch = Batch(parse_segment(line, d, 1))
            out.batches.append(batch)
            implicit, msg = None, None
        elif tag == "BTS":
            if batch is not None:
                batch.trailer = parse_segment(
                    line, batch.header.delims if batch.header else ctx, 1)
            else:
                # No BHS opened this batch: keep the BTS (it closes the bare messages before it,
                # or stands alone) so validation can report it and the segment count includes it.
                stray = implicit if implicit is not None else Batch()
                if implicit is None:
                    out.batches.append(stray)
                stray.trailer = parse_segment(line, ctx, 1)
            batch, implicit, msg = None, None, None
        elif tag == "FTS":
            out.trailer = parse_segment(line, ctx, 1)
            batch, implicit, msg = None, None, None
        elif tag == "MSH":
            d, probs = detect_delimiters(line)
            count += 1
            msg = Message([parse_segment(line, d, 1)], d, probs, count)
            target().messages.append(msg)
        else:
            if msg is None:
                count += 1
                msg = Message([], ctx, [], count)
                target().messages.append(msg)
            msg.segments.append(parse_segment(line, msg.delims, len(msg.segments) + 1))
    return out
