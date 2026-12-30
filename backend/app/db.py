"""SQLite schema and connection helper. All money values are whole rupees (integers)."""
import os
import re
import sqlite3

DB_PATH = os.environ.get("DUKANDAR_DB", "dukandar.db")

try:                       # catch this instead of sqlite3.IntegrityError so both databases work
    import psycopg.errors as _pge
    IntegrityError = (sqlite3.IntegrityError, _pge.IntegrityError)
except ImportError:
    IntegrityError = (sqlite3.IntegrityError,)


def database_url() -> str | None:
    """Postgres (Supabase) is used only when DATABASE_URL is set; SQLite is the default."""
    return os.environ.get("DATABASE_URL") or None


# ---- thin Postgres adapter: same call style as sqlite3 (execute / fetchone / fetchall, row["col"], lastrowid)
_PK = {"recurring_state": ("recurring_id", "period")}   # primary keys, for INSERT OR REPLACE


def _upsert(sql: str) -> str:
    """INSERT OR IGNORE / INSERT OR REPLACE (SQLite) -> ON CONFLICT (Postgres)."""
    import re
    if re.match(r"\s*INSERT\s+OR\s+IGNORE\s+INTO", sql, re.I):
        return re.sub(r"INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", sql, count=1, flags=re.I) + " ON CONFLICT DO NOTHING"
    m = re.match(r"\s*INSERT\s+OR\s+REPLACE\s+INTO\s+(\w+)\s*\(([^)]*)\)", sql, re.I)
    if m:
        table, cols = m.group(1), [c.strip() for c in m.group(2).split(",")]
        key = _PK.get(table, ("id",))
        sets = ", ".join(f"{c} = excluded.{c}" for c in cols if c not in key)
        body = re.sub(r"INSERT\s+OR\s+REPLACE\s+INTO", "INSERT INTO", sql, count=1, flags=re.I)
        return f"{body} ON CONFLICT ({', '.join(key)}) DO UPDATE SET {sets}"
    return sql


def translate_sql(sql: str) -> str:
    """SQLite dialect -> Postgres: `?` placeholders become %s (outside string literals), literal % is doubled for psycopg, AUTOINCREMENT ids become SERIAL, INSERT OR IGNORE/REPLACE become ON CONFLICT."""
    sql = _upsert(sql)
    out, in_str = [], False
    for ch in sql:
        if ch == "'":
            in_str = not in_str
        out.append("%s" if ch == "?" and not in_str else ("%%" if ch == "%" else ch))
    text = "".join(out)
    return text.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")


class _Row(dict):
    """Row that behaves like sqlite3.Row: row["col"], row[0], iteration yields values, keys()."""
    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)

    def __iter__(self):
        return iter(list(self.values()))


def _row_factory(cursor):
    from psycopg.rows import dict_row
    make = dict_row(cursor)
    return lambda values: _Row(make(values))


class _PgCursor:
    def __init__(self, cur, lastrowid=None):
        self._cur, self.lastrowid = cur, lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self._cur.fetchall())

    @property
    def rowcount(self):
        return self._cur.rowcount


def _register(conn) -> None:
    from psycopg.adapt import Loader

    class _Num(Loader):      # SUM/AVG return numeric: the app expects plain numbers like SQLite
        def load(self, data):
            v = float(bytes(data).decode())
            return int(v) if v.is_integer() else v
    conn.adapters.register_loader("numeric", _Num)


_POOL = None


def pool_size() -> int:
    """Pool size == number of worker threads serving requests. A request holds its connection while its handler runs
    on a worker thread, so with at least as many connections as threads no request can wait on another (no deadlock).
    Keep it below your database's connection limit (Supabase pooler or direct)."""
    return int(os.environ.get("DUKANDAR_DB_POOL", "32"))


def _get_pool(url: str):
    """One shared connection pool. Without it every request opens a new connection and Postgres/Supabase
    run out of connections under load. Requests beyond the pool size wait (up to 30 s) instead of failing."""
    global _POOL
    if _POOL is None:
        from psycopg_pool import ConnectionPool

        def configure(conn):
            conn.row_factory = _row_factory
            _register(conn)
            conn.commit()
        _POOL = ConnectionPool(url, min_size=2, max_size=pool_size(), timeout=30,
                               configure=configure, check=ConnectionPool.check_connection, open=True)
    return _POOL


class PgConnection:
    """Wraps a psycopg connection so the rest of the app (written against sqlite3) runs unchanged."""

    def __init__(self, url: str, fresh_schema: bool = False):
        import psycopg
        self._pool = None
        if fresh_schema:
            self._c = psycopg.connect(url, row_factory=_row_factory)
            _register(self._c)
        else:
            try:
                self._pool = _get_pool(url)      # the connection is checked out lazily, on first use
            except ImportError:      # psycopg_pool not installed: fall back to one connection per request
                self._pool = None
                self._c = psycopg.connect(url, row_factory=_row_factory)
                _register(self._c)
        self.schema = None
        if fresh_schema:         # isolated schema per connection, used by the test suite
            import uuid
            self.schema = "t_" + uuid.uuid4().hex[:12]
            self._c.execute(f"CREATE SCHEMA {self.schema}")
            self._c.execute(f"SET search_path TO {self.schema}")
            self._c.commit()

    @property
    def _c(self):
        # Lazy checkout: the worker thread that runs the endpoint is the one that waits for a free connection, so
        # waiting requests can never starve the threads that hold connections (that would deadlock the pool).
        if self.__dict__.get("_conn") is None:
            self._conn = self._pool.getconn()
        return self._conn

    @_c.setter
    def _c(self, value):
        self._conn = value

    def execute(self, sql: str, params=()):
        q = translate_sql(sql)
        is_insert = q.lstrip().upper().startswith("INSERT") and "RETURNING" not in q.upper() and "ON CONFLICT" not in q.upper()
        if is_insert and re.match(r"\s*INSERT\s+INTO\s+(?:recurring_state|idempotency_keys|schema_version)\b", q, re.I):
            is_insert = False        # these tables have no id column, so there is no row id to return
        if is_insert:
            q += " RETURNING id"
        # Postgres cannot store the NUL character (SQLite can). It has no real use in text, so it is dropped instead of crashing.
        params = tuple(x.replace("\x00", "") if isinstance(x, str) else x for x in params)
        cur = self._c.execute(q, params)
        last = None
        if is_insert:
            try:
                row = cur.fetchone()
                last = row["id"] if row else None
            except Exception:    # tables without an id column (e.g. schema_version)
                last = None
        return _PgCursor(cur, last)

    def executescript(self, script: str):
        for stmt in [x.strip() for x in script.split(";") if x.strip()]:
            self._c.execute(translate_sql(stmt))

    def commit(self):
        self._c.commit()

    def rollback(self):
        self._c.rollback()

    def close(self):
        if self.schema:
            try:
                self._c.rollback()
                self._c.execute(f"DROP SCHEMA {self.schema} CASCADE")
                self._c.commit()
            except Exception:
                pass
        if self._pool is not None:
            conn = self.__dict__.get("_conn")
            if conn is not None:
                self._conn = None
                try:
                    conn.rollback()
                finally:
                    self._pool.putconn(conn)
            return
        self._c.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        self.rollback() if exc_type else self.commit()
        return False

CREDIT_LEDGER_SQL = """
CREATE TABLE IF NOT EXISTS credit_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    sale_id INTEGER REFERENCES sales(id),
    kind TEXT NOT NULL CHECK (kind IN ('udhaar', 'payment', 'return')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    created_at TEXT NOT NULL
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT '',
    contact TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    login_id TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    plan TEXT NOT NULL DEFAULT 'starter',
    plan_chosen INTEGER NOT NULL DEFAULT 0,
    email_verified INTEGER NOT NULL DEFAULT 1,
    email TEXT,
    phone_norm TEXT,
    email_norm TEXT,
    voice_used INTEGER NOT NULL DEFAULT 0,
    voice_period TEXT NOT NULL DEFAULT '',
    token_ver INTEGER NOT NULL DEFAULT 0,
    terms_accepted_at TEXT,
    terms_version TEXT,
    pending_email TEXT,
    pending_email_norm TEXT,
    opening_capital INTEGER,
    capital_set_at TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    status_reason TEXT NOT NULL DEFAULT '',
    status_changed_at TEXT,
    approved_at TEXT,
    delete_at TEXT,
    export_downloaded_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plan_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    plan TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    area TEXT,
    credit_limit INTEGER NOT NULL DEFAULT 0,
    UNIQUE (shop_id, name),
    UNIQUE (shop_id, code)
);
CREATE TABLE IF NOT EXISTS inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '',
    unit_cost INTEGER NOT NULL DEFAULT 0,
    sale_price INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0,
    expiry TEXT,
    reorder_level INTEGER NOT NULL DEFAULT 5,
    UNIQUE (shop_id, name)
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    customer_id INTEGER REFERENCES customers(id),
    kind TEXT NOT NULL CHECK (kind IN ('cash', 'credit')),
    total INTEGER NOT NULL,
    paid INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'returned')),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sale_returns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    sale_id INTEGER NOT NULL UNIQUE REFERENCES sales(id),
    refund_cash INTEGER NOT NULL,
    credit_reversed INTEGER NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recurring_expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    category TEXT NOT NULL,
    label TEXT NOT NULL,
    day_of_month INTEGER NOT NULL CHECK (day_of_month BETWEEN 1 AND 31),
    amount_mode TEXT NOT NULL CHECK (amount_mode IN ('fixed', 'ask')),
    fixed_amount INTEGER,
    last_amount INTEGER,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS recurring_state (
    recurring_id INTEGER NOT NULL REFERENCES recurring_expenses(id),
    period TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('done', 'skipped', 'snoozed')),
    snooze_until TEXT,
    expense_id INTEGER,
    PRIMARY KEY (recurring_id, period)
);
CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL REFERENCES sales(id),
    item_name TEXT NOT NULL,
    qty INTEGER NOT NULL,
    unit_price INTEGER NOT NULL,
    price_source TEXT NOT NULL CHECK (price_source IN ('auto', 'custom')),
    unit_cost INTEGER
);
%CL%
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    category TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    note TEXT NOT NULL DEFAULT '',
    recurring INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cash_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    kind TEXT NOT NULL CHECK (kind IN ('owner_draw', 'owner_add', 'purchase')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supplier_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    supplier TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('bill', 'payment')),
    amount INTEGER NOT NULL CHECK (amount > 0),
    note TEXT NOT NULL DEFAULT '',
    lines TEXT NOT NULL DEFAULT '',
    method TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS galla (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    day TEXT NOT NULL,
    opening_cash INTEGER NOT NULL,
    counted_cash INTEGER,
    closed INTEGER NOT NULL DEFAULT 0,
    UNIQUE (shop_id, day)
);
CREATE TABLE IF NOT EXISTS stock_moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    item_id INTEGER NOT NULL REFERENCES inventory(id),
    delta INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK (reason IN ('purchase', 'damage', 'expired', 'count_correction', 'other')),
    note TEXT NOT NULL DEFAULT '',
    stock_after INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_value_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    day TEXT NOT NULL,
    value INTEGER NOT NULL CHECK (value >= 0),
    system_value INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    kind TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    audio_bytes INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    outcome TEXT NOT NULL DEFAULT 'ok',
    counted INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_usage_shop_time ON usage_events(shop_id, created_at);
CREATE TABLE IF NOT EXISTS login_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    ok INTEGER NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_login_shop_time ON login_events(shop_id, created_at);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    kind TEXT NOT NULL DEFAULT 'other',
    message TEXT NOT NULL,
    page TEXT NOT NULL DEFAULT '',
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    shop_id INTEGER NOT NULL REFERENCES shops(id),
    key TEXT NOT NULL,
    response TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (shop_id, key)
);
CREATE TABLE IF NOT EXISTS blocked_identities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone_norm TEXT,
    email_norm TEXT,
    shop_name TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admin_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id INTEGER NOT NULL,
    target_id INTEGER,
    shop_name TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version INTEGER NOT NULL
);
"""
SCHEMA = SCHEMA.replace("%CL%", CREDIT_LEDGER_SQL)
SCHEMA_VERSION = 9

SHOP_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_shops_phone ON shops(phone_norm) WHERE phone_norm IS NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_shops_email ON shops(email_norm) WHERE email_norm IS NOT NULL",
)


def connect(path: str | None = None):
    if path is None and database_url():
        return PgConnection(database_url())
    if path == ":memory:" and os.environ.get("DUKANDAR_TEST_PG"):    # run the unit tests on Postgres
        return PgConnection(os.environ["DUKANDAR_TEST_PG"], fresh_schema=True)
    conn = sqlite3.connect(path or DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _columns(conn, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn) -> None:
    """Bring a database made by an older version up to the current schema without losing rows."""
    if isinstance(conn, PgConnection):      # a fresh Postgres database is created from SCHEMA directly
        for col, decl in (("plan_chosen", "INTEGER NOT NULL DEFAULT 0"), ("email_verified", "INTEGER NOT NULL DEFAULT 1"), ("voice_period", "TEXT NOT NULL DEFAULT ''"), ("token_ver", "INTEGER NOT NULL DEFAULT 0"), ("terms_accepted_at", "TEXT"), ("terms_version", "TEXT"), ("pending_email", "TEXT"), ("pending_email_norm", "TEXT"), ("email", "TEXT"), ("phone_norm", "TEXT"), ("email_norm", "TEXT"), ("status", "TEXT NOT NULL DEFAULT 'active'"), ("status_reason", "TEXT NOT NULL DEFAULT ''"), ("status_changed_at", "TEXT"), ("approved_at", "TEXT"), ("delete_at", "TEXT"), ("export_downloaded_at", "TEXT")):
            conn.execute(f"ALTER TABLE shops ADD COLUMN IF NOT EXISTS {col} {decl}")
        for col, decl in (("lines", "TEXT NOT NULL DEFAULT ''"), ("method", "TEXT NOT NULL DEFAULT ''")):
            conn.execute(f"ALTER TABLE supplier_ledger ADD COLUMN IF NOT EXISTS {col} {decl}")
        conn.execute("ALTER TABLE expenses ADD COLUMN IF NOT EXISTS recurring INTEGER NOT NULL DEFAULT 0")
        conn.execute("INSERT INTO schema_version (id, version) VALUES (1, ?) "
                     "ON CONFLICT(id) DO UPDATE SET version = excluded.version", (SCHEMA_VERSION,))
        return
    adds = [
        ("expenses", "recurring", "INTEGER NOT NULL DEFAULT 0"),
        ("shops", "opening_capital", "INTEGER"),
        ("shops", "capital_set_at", "TEXT"),
        ("shops", "plan_chosen", "INTEGER NOT NULL DEFAULT 0"),
        ("shops", "email_verified", "INTEGER NOT NULL DEFAULT 1"),   # shops that exist before this column count as verified
        ("shops", "voice_period", "TEXT NOT NULL DEFAULT ''"),
        ("shops", "token_ver", "INTEGER NOT NULL DEFAULT 0"),
        ("shops", "terms_accepted_at", "TEXT"),
        ("shops", "terms_version", "TEXT"),
        ("shops", "pending_email", "TEXT"),
        ("shops", "pending_email_norm", "TEXT"),
        ("shops", "email", "TEXT"),
        ("shops", "phone_norm", "TEXT"),
        ("shops", "email_norm", "TEXT"),
        ("shops", "status", "TEXT NOT NULL DEFAULT 'active'"),
        ("shops", "status_reason", "TEXT NOT NULL DEFAULT ''"),
        ("shops", "status_changed_at", "TEXT"),
        ("shops", "approved_at", "TEXT"),
        ("shops", "delete_at", "TEXT"),
        ("shops", "export_downloaded_at", "TEXT"),
        ("supplier_ledger", "lines", "TEXT NOT NULL DEFAULT ''"),
        ("supplier_ledger", "method", "TEXT NOT NULL DEFAULT ''"),
        ("sales", "status", "TEXT NOT NULL DEFAULT 'ok'"),
        ("sale_items", "unit_cost", "INTEGER"),
        ("inventory", "reorder_level", "INTEGER NOT NULL DEFAULT 5"),
    ]
    for table, col, decl in adds:
        if col not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='credit_ledger'").fetchone()
    if row and "'return'" not in row[0]:          # CHECK on kind has to allow 'return': rebuild the table
        conn.execute("ALTER TABLE credit_ledger RENAME TO credit_ledger_old")
        conn.execute(CREDIT_LEDGER_SQL)
        conn.execute("INSERT INTO credit_ledger (id, shop_id, customer_id, sale_id, kind, amount, created_at) "
                     "SELECT id, shop_id, customer_id, sale_id, kind, amount, created_at FROM credit_ledger_old")
        conn.execute("DROP TABLE credit_ledger_old")
    conn.execute("UPDATE shops SET status = 'suspended' WHERE is_active = 0 AND status = 'active'")
    conn.execute("INSERT INTO schema_version (id, version) VALUES (1, ?) "
                 "ON CONFLICT(id) DO UPDATE SET version = excluded.version", (SCHEMA_VERSION,))


def _backfill_identity(conn) -> None:
    """Fill phone_norm for shops created before the column existed (first one wins if two share a number)."""
    from .identity import norm_phone
    seen = {r[0] for r in conn.execute("SELECT phone_norm FROM shops WHERE phone_norm IS NOT NULL")}
    for r in conn.execute("SELECT id, contact FROM shops WHERE phone_norm IS NULL AND is_admin = 0").fetchall():
        n = norm_phone(r[1])
        if n and n not in seen:
            seen.add(n)
            conn.execute("UPDATE shops SET phone_norm = ? WHERE id = ?", (n, r[0]))


def init_db(conn) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    _backfill_identity(conn)
    for stmt in SHOP_INDEXES:
        conn.execute(stmt)
    conn.commit()
