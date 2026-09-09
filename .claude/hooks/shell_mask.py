#!/usr/bin/env python3
"""Length-preserving masks of a shell command, for the hooks that parse one.

`free_bash.py` owns the read-only allowlist and `md-by-tool.py` the question of
whether a markdown file is written; both first have to know which characters of
a command are code and which are data. That masking is here because it is the
half of `free_bash.py` with no policy in it, and because the file it came from
sits under the repo's 500-line gate.

Two views come out of one walk, both the same length as the input, so an offset
found in a mask indexes the original:

  masked   every quoted span and every heredoc body blanked. Segment, pipe and
           redirect detection read this, so a `>` or `|` inside an argument is
           data and a body is never mistaken for a command.
  plain    the quotes kept, and only the body of a heredoc whose terminator is
           quoted blanked. A banned-substring scan reads this, because the
           shell runs `"$(id)"` as readily as `$(id)` but does not expand a
           `<<'EOF'` body.

A third view comes from its own walk, `_mask_single`: only single-quoted spans
are blanked. It answers "what would the shell expand", which neither of the
other two can — `masked` blanks both quote kinds and `plain` blanks neither —
and `md-by-tool.py` reads it to tell `"$(cp a docs/x.md)"`, which the shell
runs, from `'$(cp a docs/x.md)'`, which it does not.

Escapes are read the way the shell reads them: outside single quotes a
backslash consumes the next character, and inside them it does not. A newline
is a separator only where the shell makes it one: inside an open quoted span it
is data and is blanked like any other quoted character, so a multi-line commit
message is a single command here as it is in the shell.
"""
import re

#: the opening of a heredoc, capturing the terminator and its quoting.
_HEREDOC = re.compile(r'<<-?\s*([\'"]?)(\w+)\1')
#: a command separator, matched against the masked view so that one inside a
#: quoted argument is data. `|` is here and not in md-by-tool.py's own set,
#: which keeps a pipe inside its segment on purpose.
_SEGMENT = r"\n|&&|\|\||;|\|"


def _mask_line(line, quote, esc):
    """Mask one line's quoted spans, carrying quote and escape state in and out.

    Length is preserved character for character. Outside single quotes a
    backslash consumes the next character, so an escaped quote can no longer
    open or close a span and an escaped operator is not one; inside single
    quotes the shell has no escapes and neither has this.
    """
    out = []
    for c in line:
        if esc:
            out.append("x")
            esc = False
        elif c == "\\" and quote != "'":
            out.append(c)
            esc = True
        elif quote:
            out.append(c if c == quote else "x")
            if c == quote:
                quote = None
        elif c in ("'", '"'):
            quote = c
            out.append(c)
        else:
            out.append(c)
    return "".join(out), quote, esc


def _mask_all(s):
    """The (masked, plain) pair above, or (None, None) on an unbalanced quote.

    A heredoc opener is sought in the masked line, so a `<<EOF` inside quotes
    opens nothing; the terminator's text is read from the original at the same
    offsets, because masking `<<'EOF'` yields `<<'xxx'`, which no line equals.
    """
    masked, plain = [], []
    quote, esc, term, expand = None, False, None, False
    for i, line in enumerate(s.split("\n")):
        if i:
            # An escaped newline joins, and one inside an open quoted span is
            # data: the shell ends no command there, so neither does the view
            # whose job is to say which characters are code.
            masked.append("x" if (esc or quote) else "\n")
            plain.append("\n")
            esc = False
        if term is not None:
            masked.append(" " * len(line))
            plain.append(line if expand else " " * len(line))
            if line.strip() == term:
                term = None
            continue
        mline, quote, esc = _mask_line(line, quote, esc)
        masked.append(mline)
        plain.append(line)
        found = _HEREDOC.search(mline)
        if found:
            term = line[found.start(2):found.end(2)]
            expand = not found.group(1)
    if quote is not None:
        return None, None
    return "".join(masked), "".join(plain)


def _mask(s):
    """Every quoted span and heredoc body blanked, or None on an unbalanced
    quote. One argument and str|None: md-by-tool.py calls this through
    free_bash.py, which re-exports it."""
    return _mask_all(s)[0]


def _mask_single(s):
    """Every single-quoted span blanked, or None on an unbalanced quote.

    The third view, and the one that says what the shell would expand: a
    `$(...)` or a `.md` inside single quotes is literal text the shell never
    acts on, while the same inside double quotes is live. `masked` blanks both
    kinds and so cannot tell them apart; `plain` blanks neither. Length is
    preserved character for character, as in the other two.
    """
    out, quote, esc = [], None, False
    for c in s:
        if esc:
            out.append(c)
            esc = False
        elif c == "\\" and quote != "'":
            out.append(c)
            esc = True
        elif quote:
            out.append("x" if (quote == "'" and c != quote) else c)
            if c == quote:
                quote = None
        elif c in ("'", '"'):
            quote = c
            out.append(c)
        else:
            out.append(c)
    return None if quote is not None else "".join(out)


def _split(masked, orig, pattern):
    """Split orig at the positions where pattern matches in masked (same length).
    Returns a list of (masked_part, orig_part)."""
    parts, last = [], 0
    for m in re.finditer(pattern, masked):
        parts.append((masked[last:m.start()], orig[last:m.start()]))
        last = m.end()
    parts.append((masked[last:], orig[last:]))
    return parts


def _strip_heredocs(command):
    """Drop heredoc bodies: a path named only inside one is prose, not an operand.

    The opener is sought in the line's masked form, so a `<<EOF` inside quotes
    or behind a backslash-escaped quote opens nothing; the terminator's text is
    read from the original at the same offsets, because the masked form of
    `<<'EOF'` hands back `<<'xxx'`, which no line ever equals.

    Every body goes, whatever the terminator's quoting. The shell expands an
    unquoted one but runs no command in it, so a bare `cp` line inside `<<EOF`
    copies nothing; a `$(...)` in that same body does run, and the `plain` view
    of _mask_all keeps it for the banned-substring scan that catches it.
    """
    out = []
    terminator = None
    quote, esc = None, False
    for line in command.split("\n"):
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        out.append(line)
        masked, quote, esc = _mask_line(line, quote, esc)
        found = _HEREDOC.search(masked)
        if found:
            terminator = line[found.start(2):found.end(2)]
    return "\n".join(out)


def _segments(command):
    """A command's segments: continuations joined, then the masked view cut
    on a newline, `&&`, `||`, `;` or `|`. Returns (masked_part, orig_part)
    pairs, the shape free_bash._split returns, or None when the command's
    quotes never close."""
    joined = _strip_heredocs(command).replace("\\\n", "  ")
    masked, _plain = _mask_all(joined)
    if masked is None:
        return None
    return [p for p in _split(masked, joined, _SEGMENT) if p[1].strip()]
