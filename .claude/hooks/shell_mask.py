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

Escapes are read the way the shell reads them: outside single quotes a
backslash consumes the next character, and inside them it does not.
"""
import re

#: the opening of a heredoc, capturing the terminator and its quoting. Identical
#: to lane_paths._HEREDOC; the two files are loaded independently by different
#: hooks and neither imports the other.
_HEREDOC = re.compile(r'<<-?\s*([\'"]?)(\w+)\1')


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
            masked.append("x" if esc else "\n")   # an escaped newline joins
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
