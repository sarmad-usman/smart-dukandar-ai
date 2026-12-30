from app.db import translate_sql


def test_placeholders_translated():
    assert translate_sql("SELECT * FROM t WHERE a = ? AND b = ?") == "SELECT * FROM t WHERE a = %s AND b = %s"


def test_question_mark_in_string_kept_and_percent_escaped():
    assert translate_sql("SELECT '?' , name LIKE '%x' FROM t WHERE a = ?") == "SELECT '?' , name LIKE '%%x' FROM t WHERE a = %s"


def test_autoincrement_becomes_serial():
    assert "SERIAL PRIMARY KEY" in translate_sql("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT)")


def test_insert_or_ignore_and_replace_translated():
    assert translate_sql("INSERT OR IGNORE INTO shops (a) VALUES (?)").endswith("ON CONFLICT DO NOTHING")
    q = translate_sql("INSERT OR REPLACE INTO recurring_state (recurring_id, period, status) VALUES (?,?,?)")
    assert "ON CONFLICT (recurring_id, period) DO UPDATE SET status = excluded.status" in q
