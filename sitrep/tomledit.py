"""Changing sitrep.toml from the page without losing what the operator wrote.

tomllib reads TOML and nothing in the standard library writes it, and
writing the whole file anew would drop every comment. So a change is made
to the text itself: the one line that holds a key gets its value rewritten
and keeps its trailing comment; a key the file does not have yet goes in
its table, after the commented-out example when the file has one,
otherwise after the table's last key; a table the file does not have goes
on the end. [[feeds]] blocks
are added after the last one and removed whole.

These functions only edit text. sitrep/settings.py reads every result back
with tomllib and refuses it unless what comes back is what was asked for.
"""

import json
import re

# A table header, [name] or [[name]], with an optional trailing comment.
HEADER = re.compile(r"^[ \t]*(\[\[|\[)[ \t]*([A-Za-z0-9_\-]+(?:[ \t]*\.[ \t]*[A-Za-z0-9_\-]+)*)"
                    r"[ \t]*(\]\]|\])[ \t]*(?:#.*)?$")


class Unsupported(ValueError):
    """The file says this in a way a line edit cannot safely change."""


def fmt(value):
    """A Python value as TOML."""
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        # JSON's string escapes are all TOML basic-string escapes too.
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, list):
        return "[" + ", ".join(fmt(v) for v in value) + "]"
    raise TypeError("cannot write %r as TOML" % (value,))


def _headers(lines):
    """(line index, table name, is [[array]]) for each table header."""
    out = []
    for i, line in enumerate(lines):
        m = HEADER.match(line.rstrip("\r\n"))
        if m and len(m.group(1)) == len(m.group(3)):
            out.append((i, re.sub(r"[ \t]", "", m.group(2)), m.group(1) == "[["))
    return out


def _spans(lines, name, array):
    """(header line, end) for each table called name: its body runs from
    the line after the header up to, not including, end."""
    hs = _headers(lines)
    out = []
    for k, (i, n, arr) in enumerate(hs):
        if n == name and arr == array:
            out.append((i, hs[k + 1][0] if k + 1 < len(hs) else len(lines)))
    return out


def _is_content(line):
    s = line.strip()
    return bool(s) and not s.startswith("#")


def _last_content(lines, start, end):
    """The last line of a table that holds a key, or its header."""
    for i in range(end - 1, start, -1):
        if _is_content(lines[i]):
            return i
    return start


def _key_line(key):
    return re.compile(r"^([ \t]*" + re.escape(key) + r"[ \t]*=[ \t]*)")


def _value_len(rest):
    """How much of rest (what follows "key = ") is the value."""
    if rest.startswith(('"""', "'''", "[", "{")):
        raise Unsupported("a multi-line string, array or inline table")
    if rest.startswith('"'):
        i = 1
        while i < len(rest):
            c = rest[i]
            if c == "\\":
                i += 2
                continue
            if c == '"':
                return i + 1
            if c in "\r\n":
                break
            i += 1
        raise Unsupported("a string that does not close")
    if rest.startswith("'"):
        j = rest.find("'", 1)
        if j < 0 or "\n" in rest[:j]:
            raise Unsupported("a string that does not close")
        return j + 1
    stop = len(rest)
    for c in "#\r\n":
        j = rest.find(c)
        if j >= 0:
            stop = min(stop, j)
    return len(rest[:stop].rstrip())


def _ensure_newline(lines, i):
    if i >= 0 and i < len(lines) and not lines[i].endswith("\n"):
        lines[i] += "\n"


def _set_in(lines, start, end, key, value):
    """Set key in the table whose header is at start and body ends at end."""
    pat = _key_line(key)
    found = [i for i in range(start + 1, end) if pat.match(lines[i])]
    if len(found) > 1:
        raise Unsupported("%s is set twice" % key)
    if found:
        i = found[0]
        m = pat.match(lines[i])
        rest = lines[i][m.end():]
        lines[i] = m.group(1) + fmt(value) + rest[_value_len(rest):]
        return
    # Not set yet: under its commented-out example if there is one,
    # otherwise after the table's last key.
    example = re.compile(r"^[ \t]*#[ \t]*" + re.escape(key) + r"[ \t]*=")
    at = next((i for i in range(start + 1, end) if example.match(lines[i])), None)
    if at is None:
        at = _last_content(lines, start, end)
    _ensure_newline(lines, at)
    lines.insert(at + 1, "%s = %s\n" % (key, fmt(value)))


def set_value(text, path, value):
    """text with path ("station.lat", "sources.ghost.url") set to value."""
    table, key = path.rsplit(".", 1)
    lines = text.splitlines(keepends=True)
    spans = _spans(lines, table, False)
    if len(spans) > 1:
        raise Unsupported("[%s] appears twice" % table)
    if not spans:
        _ensure_newline(lines, len(lines) - 1)
        if lines and lines[-1].strip():
            lines.append("\n")
        lines += ["[%s]\n" % table, "%s = %s\n" % (key, fmt(value))]
        return "".join(lines)
    start, end = spans[0]
    _set_in(lines, start, end, key, value)
    return "".join(lines)


def block_count(text, name):
    """How many [[name]] blocks text has."""
    return len(_spans(text.splitlines(keepends=True), name, True))


def remove_block(text, name, index):
    """text without the index'th [[name]] block. Comments and blank lines
    after its last key are left: they usually belong to what follows."""
    lines = text.splitlines(keepends=True)
    start, end = _spans(lines, name, True)[index]
    last = _last_content(lines, start, end)
    if start > 0 and not lines[start - 1].strip():
        start -= 1          # and the blank line that set it apart
    del lines[start:last + 1]
    return "".join(lines)


def add_block(text, name, table):
    """text with a new [[name]] block, after the last one or at the end.
    table is a dict, written in the order given."""
    lines = text.splitlines(keepends=True)
    block = ["[[%s]]\n" % name] + ["%s = %s\n" % (k, fmt(v)) for k, v in table.items()]
    spans = _spans(lines, name, True)
    if spans:
        start, end = spans[-1]
        at = _last_content(lines, start, end)
        _ensure_newline(lines, at)
        lines[at + 1:at + 1] = ["\n"] + block
    else:
        _ensure_newline(lines, len(lines) - 1)
        if lines and lines[-1].strip():
            lines.append("\n")
        lines += block
    return "".join(lines)


def feed_count(text):
    return len(_spans(text.splitlines(keepends=True), "feeds", True))


def set_feed(text, index, key, value):
    """text with key set in the index'th [[feeds]] block."""
    lines = text.splitlines(keepends=True)
    start, end = _spans(lines, "feeds", True)[index]
    _set_in(lines, start, end, key, value)
    return "".join(lines)


def remove_feed(text, index):
    """text without the index'th [[feeds]] block. Comments and blank lines
    after its last key are left: they usually belong to what follows."""
    lines = text.splitlines(keepends=True)
    start, end = _spans(lines, "feeds", True)[index]
    last = _last_content(lines, start, end)
    if start > 0 and not lines[start - 1].strip():
        start -= 1          # and the blank line that set it apart
    del lines[start:last + 1]
    return "".join(lines)


def add_feed(text, feed):
    """text with a new [[feeds]] block, after the last one or at the end.
    feed is a dict, written in the order given."""
    lines = text.splitlines(keepends=True)
    block = ["[[feeds]]\n"] + ["%s = %s\n" % (k, fmt(v)) for k, v in feed.items()]
    spans = _spans(lines, "feeds", True)
    if spans:
        start, end = spans[-1]
        at = _last_content(lines, start, end)
        _ensure_newline(lines, at)
        lines[at + 1:at + 1] = ["\n"] + block
    else:
        _ensure_newline(lines, len(lines) - 1)
        if lines and lines[-1].strip():
            lines.append("\n")
        lines += block
    return "".join(lines)
