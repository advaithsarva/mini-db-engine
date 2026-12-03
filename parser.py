import re

KEYWORDS = {
    "select", "from", "where", "insert", "into", "values", "update", "set",
    "delete", "create", "table", "begin", "commit", "rollback",
}

_TOKEN_SPEC = [
    ("NUMBER", r"\d+(\.\d+)?"),
    ("STRING", r"'[^']*'"),
    ("IDENT", r"[A-Za-z_][A-Za-z0-9_]*"),
    ("OP", r"[(),;=*]"),
    ("SKIP", r"[ \t\r\n]+"),
    ("MISMATCH", r"."),
]
_TOKEN_RE = "|".join(f"(?P<{name}>{pattern})" for name, pattern in _TOKEN_SPEC)


class Token:
    def __init__(self, type_, value):
        self.type = type_
        self.value = value

    def __repr__(self):
        return f"Token({self.type}, {self.value!r})"


def tokenize(sql: str) -> list:
    tokens = []
    for m in re.finditer(_TOKEN_RE, sql):
        kind, value = m.lastgroup, m.group()
        if kind == "SKIP":
            continue
        if kind == "MISMATCH":
            raise SyntaxError(f"unexpected character {value!r}")
        if kind == "IDENT" and value.lower() in KEYWORDS:
            tokens.append(Token("KEYWORD", value.lower()))
        elif kind == "NUMBER":
            tokens.append(Token("NUMBER", float(value) if "." in value else int(value)))
        elif kind == "STRING":
            tokens.append(Token("STRING", value[1:-1]))
        else:
            tokens.append(Token(kind, value))
    tokens.append(Token("EOF", None))
    return tokens


class Parser:
    def __init__(self, tokens: list):
        self.tokens = tokens
        self.pos = 0

    def _peek(self) -> Token:
        return self.tokens[self.pos]

    def _advance(self) -> Token:
        t = self.tokens[self.pos]
        self.pos += 1
        return t

    def _expect(self, type_, value=None) -> Token:
        t = self._advance()
        if t.type != type_ or (value is not None and t.value != value):
            raise SyntaxError(f"expected {type_} {value!r}, got {t}")
        return t

    def _kw(self, name) -> bool:
        t = self._peek()
        return t.type == "KEYWORD" and t.value == name

    def _op(self, value) -> bool:
        t = self._peek()
        return t.type == "OP" and t.value == value

    def parse(self) -> dict:
        t = self._peek()
        dispatch = {
            "select": self.parse_select, "insert": self.parse_insert,
            "update": self.parse_update, "delete": self.parse_delete,
            "create": self.parse_create_table,
        }
        if t.type == "KEYWORD" and t.value in dispatch:
            return dispatch[t.value]()
        if t.type == "KEYWORD" and t.value in ("begin", "commit", "rollback"):
            self._advance()
            return {"type": t.value}
        raise SyntaxError(f"unexpected token {t}")

    def _parse_where_opt(self):
        if not self._kw("where"):
            return None
        self._advance()
        column = self._expect("IDENT").value
        self._expect("OP", "=")
        value = self._advance().value
        return {"column": column, "op": "=", "value": value}

    def parse_select(self) -> dict:
        self._expect("KEYWORD", "select")
        if self._op("*"):
            self._advance()
            columns = "*"
        else:
            columns = [self._expect("IDENT").value]
            while self._op(","):
                self._advance()
                columns.append(self._expect("IDENT").value)
        self._expect("KEYWORD", "from")
        table = self._expect("IDENT").value
        where = self._parse_where_opt()
        return {"type": "select", "columns": columns, "table": table, "where": where}

    def parse_insert(self) -> dict:
        self._expect("KEYWORD", "insert")
        self._expect("KEYWORD", "into")
        table = self._expect("IDENT").value
        # The column list is optional: `INSERT INTO t VALUES (...)` fills the
        # table's columns in declared order (columns=None; cli._insert resolves it).
        columns = None
        if self._op("("):
            self._advance()
            columns = [self._expect("IDENT").value]
            while self._op(","):
                self._advance()
                columns.append(self._expect("IDENT").value)
            self._expect("OP", ")")
        self._expect("KEYWORD", "values")
        self._expect("OP", "(")
        values = [self._advance().value]
        while self._op(","):
            self._advance()
            values.append(self._advance().value)
        self._expect("OP", ")")
        return {"type": "insert", "table": table, "columns": columns, "values": values}

    def parse_update(self) -> dict:
        self._expect("KEYWORD", "update")
        table = self._expect("IDENT").value
        self._expect("KEYWORD", "set")
        assignments = {}
        while True:
            col = self._expect("IDENT").value
            self._expect("OP", "=")
            assignments[col] = self._advance().value
            if not self._op(","):
                break
            self._advance()
        where = self._parse_where_opt()
        return {"type": "update", "table": table, "assignments": assignments, "where": where}

    def parse_delete(self) -> dict:
        self._expect("KEYWORD", "delete")
        self._expect("KEYWORD", "from")
        table = self._expect("IDENT").value
        where = self._parse_where_opt()
        return {"type": "delete", "table": table, "where": where}

    def parse_create_table(self) -> dict:
        self._expect("KEYWORD", "create")
        self._expect("KEYWORD", "table")
        table = self._expect("IDENT").value
        self._expect("OP", "(")
        columns = []
        while True:
            name = self._expect("IDENT").value
            col_type = self._expect("IDENT").value
            columns.append((name, col_type))
            if not self._op(","):
                break
            self._advance()
        self._expect("OP", ")")
        return {"type": "create_table", "table": table, "columns": columns}
