"""
sexpr.py - Read and write KiCad S-expression files

KiCad files (.kicad_sym, .kicad_sch, .kicad_pcb) are S-expressions:
nested lists in parentheses. A list is a Python list here, an atom is a
str. Quoted strings are kept as Q (a str subclass) so they are written
back with quotes.
"""


class Q(str):
    """A quoted string"""


def parse(text):
    tokens = _tokenize(text)
    pos = 0

    def read():
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        if tok == "(":
            lst = []
            while tokens[pos] != ")":
                lst.append(read())
            pos += 1
            return lst
        return tok

    return read()


def _tokenize(text):
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c in "()":
            out.append(c)
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while text[j] != '"':
                if text[j] == "\\":
                    nxt = text[j + 1]
                    buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"'}.get(nxt, nxt))
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            out.append(Q("".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n()"':
                j += 1
            out.append(text[i:j])
            i = j
    return out


def dump(node, indent=0):
    """Write an S-expression, one list per line when it holds lists"""
    if not isinstance(node, list):
        if isinstance(node, Q):
            return '"' + node.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
        return str(node)
    if not any(isinstance(x, list) for x in node):
        return "(" + " ".join(dump(x) for x in node) + ")"
    pad = "\t" * (indent + 1)
    head = []
    rest = []
    for x in node:
        if isinstance(x, list) or rest:
            rest.append(x)
        else:
            head.append(x)
    s = "(" + " ".join(dump(x) for x in head)
    for x in rest:
        s += "\n" + pad + dump(x, indent + 1)
    return s + "\n" + "\t" * indent + ")"


def find(node, key):
    """First child list that starts with key"""
    for x in node:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def find_all(node, key):
    return [x for x in node if isinstance(x, list) and x and x[0] == key]


def walk(node):
    """All lists in the tree"""
    if isinstance(node, list):
        yield node
        for x in node:
            yield from walk(x)
