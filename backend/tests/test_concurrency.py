"""Many simultaneous sales of the same item must never oversell (no negative stock, no double counting)."""
import threading
from datetime import datetime

from app.db import connect, init_db
from app.security import hash_password
from app.tools import ToolError, dispatch


def test_concurrent_sales_never_oversell(tmp_path):
    path = str(tmp_path / "race.db")
    c = connect(path)
    init_db(c)
    c.execute("INSERT INTO shops (name, owner, city, login_id, password_hash, created_at) VALUES (?,?,?,?,?,?)",
              ("S", "O", "C", "s1", hash_password("pw"), datetime.now().isoformat()))
    c.commit()
    dispatch(c, 1, "update_inventory", {"name": "Cheeni 1 kg", "sale_price": 155, "unit_cost": 140, "add_stock": 5})
    c.close()
    ok, refused = [], []

    def sell():
        conn = connect(path)
        try:
            dispatch(conn, 1, "record_sale", {"items": [{"name": "Cheeni 1 kg", "qty": 1}], "kind": "cash"})
            ok.append(1)
        except ToolError:
            refused.append(1)
        finally:
            conn.close()

    threads = [threading.Thread(target=sell) for _ in range(25)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    c = connect(path)
    stock = c.execute("SELECT stock FROM inventory WHERE name = 'Cheeni 1 kg'").fetchone()[0]
    sales = c.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
    c.close()
    assert len(ok) == 5 and len(refused) == 20
    assert stock == 0 and sales == 5
