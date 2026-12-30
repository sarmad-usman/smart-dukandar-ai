"""Create the database, one super-admin and one DEMO shop with 30 days of sample data.
Run from the backend folder:  python -m scripts.seed
Admin login: admin / admin12345  (change it!)   Demo shop login: madina01 / demo12345
Everything in the demo shop is FAKE: expense notes start with [DEMO], stock moves say "DEMO seed", and the
shop owner is "Sarmad Usman". Delete the database file to start clean."""
import random
from datetime import date, datetime, timedelta

from app import galla, recurring, stock
from app.db import connect, init_db
from app.security import hash_password
from app.tools import ToolError, dispatch

# name, cost, price, aliases, daily popularity (1 = common), shelf life in days
ITEMS = [
    ("Tapal Danedar patti", 410, 450, "tapal,danedar", 3, 365), ("Cheeni 1 kg", 140, 155, "cheeni,sugar", 6, 540),
    ("Aata 5 kg", 960, 1020, "aata,atta", 4, 120), ("Cooking oil 1 L", 480, 520, "oil,tel", 4, 300),
    ("Chawal 1 kg", 230, 260, "chawal,rice", 3, 400), ("Daal Masoor 1 kg", 250, 280, "masoor", 2, 400),
    ("Daal Chana 1 kg", 230, 255, "chana", 2, 400), ("Namak 800 g", 40, 50, "namak,salt", 2, 700),
    ("Doodh 1 L", 190, 210, "doodh,milk", 6, 6), ("Bread", 110, 130, "bread,double roti", 5, 4),
    ("Anday dozen", 280, 320, "anday,eggs", 4, 12), ("Surf Excel 1 kg", 480, 540, "surf", 2, 600),
    ("Lux soap", 95, 110, "lux", 3, 700), ("Lifebuoy soap", 85, 100, "lifebuoy", 3, 700),
    ("Biscuit pack", 40, 50, "biscuit", 5, 180), ("Rusk", 120, 140, "rusk", 2, 120),
    ("Sooji 1 kg", 150, 175, "sooji", 1, 300), ("Besan 500 g", 150, 170, "besan", 1, 300),
    ("Lal mirch 200 g", 190, 220, "mirch", 1, 400), ("Haldi 200 g", 160, 185, "haldi", 1, 400),
    ("Chai whitener", 330, 370, "whitener,tarang", 2, 300), ("Maggi noodles", 45, 55, "maggi", 4, 240),
    ("Ghee 1 kg", 780, 850, "ghee", 1, 365), ("Matches", 8, 10, "matches,machis", 3, 900),
    ("Candle pack", 60, 75, "candle,mombatti", 1, 900),
]
CUSTOMERS = [("Ali", "03001234567", 2000), ("Imran", "03111234567", 1500), ("Bashir Store", "03211234567", 3000),
             ("Sana", "03331234567", 1000), ("Haji Rafiq", "03451234567", 2500), ("Nadia Baji", "03021234567", 1200),
             ("Usman", "03141234567", 1800), ("Khalid Bhai", "03231234567", 2200)]


def main(days: int = 30, today: date | None = None):
    today = today or date.today()
    conn = connect()
    init_db(conn)
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute("INSERT OR IGNORE INTO shops (name, login_id, password_hash, is_admin, created_at) VALUES (?,?,?,?,?)",
                 ("Platform Admin", "admin", hash_password("admin12345"), 1, now))
    conn.execute("INSERT OR IGNORE INTO shops (name, owner, contact, city, login_id, phone_norm, password_hash, created_at) "
                 "VALUES (?,?,?,?,?,?,?,?)", ("Madina Kiryana Store", "Sarmad Usman", "03001112233", "Faisalabad", "madina01",
                                              "03001112233", hash_password("demo12345"), now))
    conn.commit()
    shop_id = conn.execute("SELECT id FROM shops WHERE login_id = 'madina01'").fetchone()["id"]
    if conn.execute("SELECT COUNT(*) c FROM sales WHERE shop_id = ?", (shop_id,)).fetchone()["c"]:
        print("Demo shop already has sales; nothing seeded. Delete the .db file to start clean.")
        return
    rng = random.Random(7)
    start = datetime.combine(today - timedelta(days=days), datetime.min.time()).replace(hour=8)

    galla.capital_setup(conn, shop_id, 60000, now=start)
    ids = {}
    for name, cost, price, aliases, _, shelf in ITEMS:
        dispatch(conn, shop_id, "update_inventory", {"name": name, "unit_cost": cost, "sale_price": price, "aliases": aliases})
        ids[name] = conn.execute("SELECT id FROM inventory WHERE shop_id = ? AND name = ?", (shop_id, name)).fetchone()["id"]
        stock.adjust_stock(conn, shop_id, ids[name], 150, "purchase", "DEMO seed opening stock", now=start)
    for name, phone, limit in CUSTOMERS:
        dispatch(conn, shop_id, "manage_credit", {"action": "add_customer", "customer_name": name, "phone": phone,
                                                  "credit_limit": limit})

    weights = [i[4] for i in ITEMS]
    names = [i[0] for i in ITEMS]
    for n in range(80):                                   # 80 sales over the last `days` days, oldest first
        pass
    stamps = sorted(start + timedelta(days=rng.randrange(days), hours=rng.randrange(1, 13), minutes=rng.randrange(60))
                    for _ in range(80))
    for ts in stamps:
        chosen = {rng.choices(names, weights)[0] for _ in range(rng.randint(1, 3))}
        items = [{"name": n, "qty": rng.randint(1, 3)} for n in sorted(chosen)]
        credit = rng.random() < 0.3
        who = rng.choice(CUSTOMERS)[0] if credit else None
        try:
            dispatch(conn, shop_id, "record_sale", {"kind": "credit" if credit else "cash", "customer_name": who,
                                                    "items": items, "allow_over_limit": True, "confirmed": True}, ts)
        except ToolError:
            continue
    for ts in stamps[::9]:                                # some udhaar payments
        who = rng.choice(CUSTOMERS)[0]
        try:
            bal = dispatch(conn, shop_id, "manage_credit", {"action": "balance", "customer_name": who})["balance"]
            if bal > 100:
                dispatch(conn, shop_id, "manage_credit", {"action": "payment", "customer_name": who,
                                                          "amount": max(50, bal // 2)}, ts + timedelta(hours=2))
        except ToolError:
            pass
    for d in range(days):                                 # small daily expenses
        ts = start + timedelta(days=d, hours=6)
        dispatch(conn, shop_id, "log_expense", {"category": "tea", "amount": rng.choice([100, 150, 200]),
                                                "note": "[DEMO] chai"}, ts)
        if d % 6 == 0:
            dispatch(conn, shop_id, "log_expense", {"category": "transport", "amount": rng.choice([500, 700, 900]),
                                                    "note": "[DEMO] saman ki dhulai"}, ts)
    recurring.add_recurring(conn, shop_id, "rent", "Kiraya", 1, "fixed", 15000)
    recurring.add_recurring(conn, shop_id, "wages", "Tankhwah", 10, "fixed", 12000)
    recurring.add_recurring(conn, shop_id, "electricity", "Bijli bill", max(1, min(28, today.day)), "ask")
    try:
        galla.open_day(conn, shop_id, None, today.isoformat())
    except ToolError:
        pass
    n = conn.execute("SELECT COUNT(*) c FROM sales WHERE shop_id = ?", (shop_id,)).fetchone()["c"]
    print(f"Seeded DEMO data: {len(ITEMS)} items, {len(CUSTOMERS)} customers, {n} sales over {days} days.")
    print("Admin: admin/admin12345   Shop: madina01/demo12345")


if __name__ == "__main__":
    main()
