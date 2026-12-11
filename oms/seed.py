"""Synthetic data for Maison Veloce (fictional luxury shoemaker, Milan).

Deterministic: the same seed always produces the same database. All people are
fictional, all e-mails use example.com. A few hand-written "story" orders give the
three demos and many eval scenarios a known starting point.
"""

from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from oms.db import DEFAULT_NOW, connect, create_schema
from oms.rules import order_status

SEED = 42
N_ORDERS = 500
N_CUSTOMERS = 320

MODELS = {  # code: (name, price EUR, colours)
    "COR": ("Corsa", 520.0, ["BIA", "NER", "BLU"]),  # leather sneaker
    "ALT": ("Alta", 690.0, ["NER", "CUO", "BIA"]),  # penny loafer
    "BRE": ("Brera", 450.0, ["BOR", "VER", "NER"]),  # derby
    "LID": ("Lido", 390.0, ["SAB", "BLU", "BIA"]),  # Chelsea boot
    "VEL": (
        "Vela",
        820.0,
        ["ARG", "NER", "ROS"],
    ),  # lace-up ankle boot, Atelier personalisation
}
COLOURS = {
    "BIA": "white",
    "NER": "black",
    "BLU": "navy",
    "CUO": "tobacco suede",
    "BOR": "bordeaux",
    "VER": "racing green",
    "SAB": "sand suede",
    "ARG": "silver laminated",
    "ROS": "rosso suede",
}
SIZES = ["39", "40", "41", "42"]

WAREHOUSES = [
    ("WH-EU-MIL", "Milan Central Warehouse", "EU", "Milan", "IT", 12.0, 2, "DHL"),
    ("WH-EU-RTM", "Rotterdam EU Hub", "EU", "Rotterdam", "NL", 10.0, 3, "DHL"),
    ("WH-US-NJ", "New Jersey US Warehouse", "US", "Edison", "US", 14.0, 2, "UPS"),
    ("WH-US-LAX", "Los Angeles US Warehouse", "US", "Ontario", "US", 14.0, 3, "UPS"),
]
# (id, city, country, region, ships to customers)
STORES = [
    ("ST-MIL-01", "Milan", "IT", "EU", True),
    ("ST-MIL-02", "Milan", "IT", "EU", False),
    ("ST-ROM-01", "Rome", "IT", "EU", True),
    ("ST-ROM-02", "Rome", "IT", "EU", False),
    ("ST-FLR-01", "Florence", "IT", "EU", False),
    ("ST-VCE-01", "Venice", "IT", "EU", False),
    ("ST-PAR-01", "Paris", "FR", "EU", True),
    ("ST-PAR-02", "Paris", "FR", "EU", True),
    ("ST-PAR-03", "Paris", "FR", "EU", False),
    ("ST-LYS-01", "Lyon", "FR", "EU", False),
    ("ST-NCE-01", "Nice", "FR", "EU", False),
    ("ST-LON-01", "London", "GB", "EU", True),
    ("ST-LON-02", "London", "GB", "EU", False),
    ("ST-MAD-01", "Madrid", "ES", "EU", True),
    ("ST-BCN-01", "Barcelona", "ES", "EU", False),
    ("ST-BER-01", "Berlin", "DE", "EU", True),
    ("ST-MUC-01", "Munich", "DE", "EU", False),
    ("ST-AMS-01", "Amsterdam", "NL", "EU", False),
    ("ST-BRU-01", "Brussels", "BE", "EU", False),
    ("ST-ZRH-01", "Zurich", "CH", "EU", False),
    ("ST-GVA-01", "Geneva", "CH", "EU", False),
    ("ST-VIE-01", "Vienna", "AT", "EU", False),
    ("ST-CPH-01", "Copenhagen", "DK", "EU", False),
    ("ST-STO-01", "Stockholm", "SE", "EU", False),
    ("ST-LIS-01", "Lisbon", "PT", "EU", False),
    ("ST-MCM-01", "Monaco", "MC", "EU", False),
    ("ST-NYC-01", "New York", "US", "US", True),
    ("ST-NYC-02", "New York", "US", "US", False),
    ("ST-MIA-01", "Miami", "US", "US", True),
    ("ST-LAX-01", "Los Angeles", "US", "US", True),
    ("ST-LAX-02", "Los Angeles", "US", "US", False),
    ("ST-SFO-01", "San Francisco", "US", "US", False),
    ("ST-CHI-01", "Chicago", "US", "US", False),
    ("ST-LAS-01", "Las Vegas", "US", "US", False),
    ("ST-DAL-01", "Dallas", "US", "US", False),
    ("ST-BOS-01", "Boston", "US", "US", False),
]

FIRST = {
    "fr": [
        "Élise",
        "Inès",
        "Hugo",
        "Louis",
        "Chloé",
        "Manon",
        "Julien",
        "Claire",
        "Antoine",
        "Léa",
    ],
    "it": [
        "Giulia",
        "Marco",
        "Chiara",
        "Luca",
        "Sofia",
        "Matteo",
        "Elena",
        "Davide",
        "Marta",
        "Paolo",
    ],
    "en": ["Emma", "James", "Olivia", "Henry", "Amelia", "Jack", "Grace", "Oliver", "Ava", "Noah"],
    "de": ["Anna", "Lukas", "Lena", "Felix", "Mia", "Jonas", "Clara", "Paul", "Hannah", "Max"],
    "es": ["Lucía", "Pablo", "Carmen", "Diego", "Alba", "Javier", "Elena", "Mateo", "Sara", "Hugo"],
}
LAST = {
    "fr": ["Marchand", "Dubois", "Lefèvre", "Girard", "Fontaine", "Rousseau", "Morel", "Blanc"],
    "it": ["Ferraro", "Colombo", "Ricci", "Marino", "Greco", "Bruno", "Galli", "Conti"],
    "en": ["Harper", "Bennett", "Carter", "Hughes", "Foster", "Reed", "Sutton", "Walsh"],
    "de": ["Becker", "Wagner", "Hofmann", "Schulz", "Keller", "Wolf", "Krüger", "Vogel"],
    "es": ["García", "Navarro", "Ruiz", "Ortega", "Molina", "Castro", "Romero", "Iglesias"],
}
COUNTRIES = {  # country: (language, region, cities)
    "FR": ("fr", "EU", ["Paris", "Lyon", "Nice", "Bordeaux"]),
    "IT": ("it", "EU", ["Milan", "Rome", "Florence", "Turin"]),
    "GB": ("en", "EU", ["London", "Manchester", "Edinburgh"]),
    "DE": ("de", "EU", ["Berlin", "Munich", "Hamburg"]),
    "ES": ("es", "EU", ["Madrid", "Barcelona", "Valencia"]),
    "US": ("en", "US", ["New York", "Los Angeles", "Miami", "Chicago", "San Francisco"]),
}
COUNTRY_WEIGHTS = {"FR": 18, "IT": 16, "GB": 12, "DE": 10, "ES": 8, "US": 36}


def sku(model: str, colour: str, size: str) -> str:
    return f"VLC-{model}-{colour}-{size}"


@dataclass
class Line:
    sku: str
    quantity: int = 1
    personalised: bool = False
    price: float | None = None


class Seeder:
    def __init__(self, conn: sqlite3.Connection, rng: random.Random, now: datetime) -> None:
        self.conn = conn
        self.rng = rng
        self.now = now
        self.fulfilment_seq = 0
        self.locations: dict[str, dict] = {}
        self.prices: dict[str, float] = {}

    # ---------------------------------------------------------------- reference
    def products(self) -> None:
        for code, (name, price, colours) in MODELS.items():
            for c in colours:
                for s in SIZES:
                    k = sku(code, c, s)
                    self.prices[k] = price
                    self.conn.execute(
                        "INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)",
                        (k, name, COLOURS[c], s, f"Veloce {name} {COLOURS[c]}", price),
                    )

    def locations_(self) -> None:
        rows = []
        for lid, name, region, city, country, cost, lead, carrier in WAREHOUSES:
            rows.append((lid, name, "warehouse", region, city, country, 1, cost, lead))
            self.locations[lid] = {"region": region, "carrier": carrier, "type": "warehouse"}
        for lid, city, country, region, ships in STORES:
            name = f"Maison Veloce {city} {lid[-2:]}"
            cost, lead = (22.0, 2) if ships else (0.0, 0)
            rows.append((lid, name, "store", region, city, country, int(ships), cost, lead))
            self.locations[lid] = {"region": region, "carrier": "Local courier", "type": "store"}
        self.conn.executemany("INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)

    def inventory(self) -> None:
        rows = []
        for k in self.prices:
            for lid, loc in self.locations.items():
                if loc["type"] == "warehouse":
                    qty = self.rng.choice([0, 3, 6, 10, 15, 25])
                else:
                    qty = self.rng.choice([0, 0, 0, 1, 1, 2, 3])
                rows.append((k, lid, qty, 0))
        self.conn.executemany("INSERT INTO inventory_positions VALUES (?, ?, ?, ?)", rows)

    def customers(self) -> list[tuple[str, str, str]]:
        out, used = [], set()
        countries = list(COUNTRY_WEIGHTS)
        weights = list(COUNTRY_WEIGHTS.values())
        for i in range(1, N_CUSTOMERS + 1):
            country = self.rng.choices(countries, weights)[0]
            lang = COUNTRIES[country][0]
            first, last = self.rng.choice(FIRST[lang]), self.rng.choice(LAST[lang])
            email = f"{_ascii(first)}.{_ascii(last)}@example.com".lower()
            n = 2
            while email in used:
                email = f"{_ascii(first)}.{_ascii(last)}{n}@example.com".lower()
                n += 1
            used.add(email)
            tier = "vic" if self.rng.random() < 0.1 else "standard"
            cid = f"CUST-{i:04d}"
            self.conn.execute(
                "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid, first, last, email, lang, country, tier),
            )
            out.append((cid, country, tier))
        return out

    # -------------------------------------------------------------------- orders
    def _fid(self) -> str:
        self.fulfilment_seq += 1
        return f"FUL-{self.fulfilment_seq:05d}"

    def _available(self, k: str, lid: str) -> int:
        r = self.conn.execute(
            "SELECT on_hand - reserved FROM inventory_positions WHERE sku = ? AND location_id = ?",
            (k, lid),
        ).fetchone()
        return int(r[0]) if r else 0

    def _pick_location(self, region: str, lines: list[Line]) -> str:
        warehouses = [
            lid for lid, x in self.locations.items() if x["region"] == region and x["type"] == "warehouse"
        ]
        for lid in warehouses:
            if all(self._available(ln.sku, lid) >= ln.quantity for ln in lines):
                return lid
        return warehouses[0]  # stock will be topped up (it was there when the order was placed)

    def order(
        self,
        oid: str,
        customer: str,
        country: str,
        lines: list[Line],
        age_days: float,
        stage: str,
        location: str | None = None,
        city: str | None = None,
        shipping: str = "standard",
        channel: str = "web",
    ) -> list[str]:
        """Insert an order whose single fulfilment is at `stage`. Returns the line ids."""
        region = COUNTRIES[country][1]
        created = self.now - timedelta(days=age_days)
        lid = location or self._pick_location(region, lines)
        lead = 1 if shipping == "express" else 3
        promised = created + timedelta(days=lead + 2)
        city = city or self.rng.choice(COUNTRIES[country][2])
        self.conn.execute(
            "INSERT INTO orders VALUES (?, ?, ?, 'confirmed', ?, ?, ?, ?, ?, ?)",
            (
                oid,
                customer,
                channel,
                region,
                city,
                country,
                shipping,
                promised.isoformat(),
                created.isoformat(),
            ),
        )
        fid = self._fid()
        carrier = self.locations[lid]["carrier"]
        shipped = delivered = tracking = None
        if stage in ("shipped", "delivered"):
            shipped = (created + timedelta(days=1)).isoformat()
            tracking = f"{carrier[:3].upper()}{self.rng.randint(10**9, 10**10 - 1)}"
        if stage == "delivered":
            delivered = (created + timedelta(days=min(lead + 1, max(age_days - 0.2, 1)))).isoformat()
        self.conn.execute(
            "INSERT INTO fulfilments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                fid,
                oid,
                lid,
                stage,
                carrier if shipped else None,
                tracking,
                created.isoformat(),
                shipped,
                delivered,
            ),
        )
        line_status = {
            "pending": "allocated",
            "picked": "allocated",
            "exception": "exception",
            "shipped": "shipped",
            "delivered": "delivered",
        }[stage]
        ids = []
        for n, ln in enumerate(lines, start=1):
            reserved = 0
            if stage in ("pending", "picked"):
                if self._available(ln.sku, lid) < ln.quantity:
                    self.conn.execute(
                        "UPDATE inventory_positions SET on_hand = on_hand + ? "
                        "WHERE sku = ? AND location_id = ?",
                        (ln.quantity, ln.sku, lid),
                    )
                self.conn.execute(
                    "UPDATE inventory_positions SET reserved = reserved + ? "
                    "WHERE sku = ? AND location_id = ?",
                    (ln.quantity, ln.sku, lid),
                )
                reserved = ln.quantity
            line_id = f"{oid}-{n}"
            self.conn.execute(
                "INSERT INTO order_lines VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    line_id,
                    oid,
                    n,
                    ln.sku,
                    ln.quantity,
                    ln.price or self.prices[ln.sku],
                    int(ln.personalised),
                    line_status,
                    fid,
                    reserved,
                ),
            )
            ids.append(line_id)
        self.refresh_status(oid)
        return ids

    def refresh_status(self, oid: str) -> None:
        statuses = [
            r[0] for r in self.conn.execute("SELECT status FROM order_lines WHERE order_id = ?", (oid,))
        ]
        self.conn.execute("UPDATE orders SET status = ? WHERE id = ?", (order_status(statuses), oid))

    def random_lines(self) -> list[Line]:
        n = self.rng.choices([1, 2, 3], [60, 32, 8])[0]
        lines: list[Line] = []
        for _ in range(n):
            code = self.rng.choice(list(MODELS))
            k = sku(code, self.rng.choice(MODELS[code][2]), self.rng.choice(SIZES))
            personalised = code == "VEL" and self.rng.random() < 0.35
            lines.append(Line(k, self.rng.choices([1, 2], [92, 8])[0], personalised))
        return lines

    def add_return(self, oid: str, line_id: str, reason: str, refunded: bool, age_days: float) -> None:
        line = self.conn.execute("SELECT * FROM order_lines WHERE id = ?", (line_id,)).fetchone()
        rid = f"RET-{self.conn.execute('SELECT COUNT(*) FROM returns').fetchone()[0] + 1:05d}"
        ts = (self.now - timedelta(days=age_days)).isoformat()
        status = "refunded" if refunded else "requested"
        self.conn.execute(
            "INSERT INTO returns VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
            (rid, oid, line_id, line["quantity"], reason, status, ts),
        )
        self.conn.execute(
            "UPDATE order_lines SET status = ? WHERE id = ?",
            ("returned" if refunded else "return_requested", line_id),
        )
        if refunded:
            amount = line["unit_price_eur"] * line["quantity"]
            fid = f"RFD-{self.conn.execute('SELECT COUNT(*) FROM refunds').fetchone()[0] + 1:05d}"
            self.conn.execute(
                "INSERT INTO refunds VALUES (?, ?, ?, ?, 'issued', 'customer return', ?)",
                (fid, oid, rid, amount, ts),
            )


def _ascii(s: str) -> str:
    table = str.maketrans("éèêëàâäîïôöûüùçñíóúÉ", "eeeeaaaiioouuucniouE")
    return s.translate(table)


def _stage_for_age(rng: random.Random, age: float) -> str:
    if age > 8:
        return "delivered"
    if age > 3:
        return "shipped"
    if age > 1:
        return rng.choice(["picked", "pending"])
    return "pending"


# Story customers and orders: known starting points for demos and eval scenarios.
STORY_CUSTOMERS = [
    # id, first, last, email, language, country, tier
    ("CUST-0901", "Élise", "Marchand", "elise.marchand@example.com", "fr", "FR", "vic"),
    ("CUST-0902", "Inès", "Dubois", "ines.dubois@example.com", "fr", "FR", "standard"),
    ("CUST-0903", "Oliver", "Grant", "oliver.grant@example.com", "en", "GB", "standard"),
    ("CUST-0904", "Sophie", "Lambert", "sophie.lambert@example.com", "fr", "FR", "standard"),
    ("CUST-0905", "Ava", "Collins", "ava.collins@example.com", "en", "US", "vic"),
    ("CUST-0906", "Marco", "Bellini", "marco.bellini@example.com", "it", "IT", "standard"),
]


def story_orders(s: Seeder) -> None:
    c = s.conn
    c.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", STORY_CUSTOMERS)

    # UC1 / demo-1: VIC customer in Paris, express order of 2 pairs from the Milan warehouse.
    # The Alta black 40 turns out to be out of stock in Milan: the fulfilment is in exception.
    alt, cor = sku("ALT", "NER", "40"), sku("COR", "BIA", "41")
    for lid, on_hand in [
        ("WH-EU-MIL", 0),
        ("WH-EU-RTM", 0),
        ("ST-PAR-01", 2),
        ("ST-PAR-02", 0),
        ("ST-MIL-01", 1),
        ("ST-LON-01", 1),
        ("WH-US-NJ", 6),
    ]:
        c.execute(
            "UPDATE inventory_positions SET on_hand = ?, reserved = 0 WHERE sku = ? AND location_id = ?",
            (on_hand, alt, lid),
        )
    for lid, on_hand in [("WH-EU-MIL", 8), ("ST-PAR-01", 2)]:
        c.execute(
            "UPDATE inventory_positions SET on_hand = ? WHERE sku = ? AND location_id = ?",
            (on_hand, cor, lid),
        )
    ids = s.order(
        "MV-10482",
        "CUST-0901",
        "FR",
        [Line(alt), Line(cor)],
        0.4,
        "pending",
        location="WH-EU-MIL",
        city="Paris",
        shipping="express",
    )
    # the Alta line could not be reserved in Milan: release it and flag the exception
    c.execute(
        "UPDATE inventory_positions SET reserved = reserved - 1, on_hand = on_hand - 1 "
        "WHERE sku = ? AND location_id = 'WH-EU-MIL'",
        (alt,),
    )
    c.execute("UPDATE order_lines SET reserved_qty = 0 WHERE id = ?", (ids[0],))
    c.execute("UPDATE fulfilments SET status = 'exception' WHERE order_id = 'MV-10482'")
    c.execute("UPDATE order_lines SET status = 'exception' WHERE order_id = 'MV-10482'")
    c.execute(
        "INSERT INTO order_notes (order_id, author, text, created_at) VALUES "
        "('MV-10482', 'system', 'Pick failed at WH-EU-MIL: VLC-ALT-NER-40 not found (stock "
        "count 0). Fulfilment set to exception.', ?)",
        ((s.now - timedelta(hours=2)).isoformat(),),
    )
    s.refresh_status("MV-10482")

    # UC2 / demo-2: customer asks where her order is and cancels a pair not shipped yet.
    # Two parcels: Brera shipped from Milan, Lido still pending in Rotterdam.
    s.order(
        "MV-10311",
        "CUST-0902",
        "FR",
        [Line(sku("BRE", "BOR", "39"))],
        4,
        "shipped",
        location="WH-EU-MIL",
        city="Lyon",
    )
    lido = sku("LID", "SAB", "39")
    c.execute(
        "UPDATE inventory_positions SET on_hand = MAX(on_hand, 2) "
        "WHERE sku = ? AND location_id = 'WH-EU-RTM'",
        (lido,),
    )
    fid = s._fid()
    c.execute(
        "INSERT INTO fulfilments VALUES (?, 'MV-10311', 'WH-EU-RTM', 'pending', NULL, NULL, ?, NULL, NULL)",
        (fid, (s.now - timedelta(days=4)).isoformat()),
    )
    c.execute(
        "INSERT INTO order_lines VALUES ('MV-10311-2', 'MV-10311', 2, ?, 1, 390, 0, 'allocated', ?, 1)",
        (lido, fid),
    )
    c.execute(
        "UPDATE inventory_positions SET reserved = reserved + 1 WHERE sku = ? AND location_id = 'WH-EU-RTM'",
        (lido,),
    )
    s.refresh_status("MV-10311")

    # UC2 bis: size exchange. Corsa black 40 delivered 10 days ago, customer needs a 41.
    s.order(
        "MV-10377",
        "CUST-0903",
        "GB",
        [Line(sku("COR", "NER", "40"))],
        12,
        "delivered",
        location="WH-EU-RTM",
        city="London",
    )
    c.execute(
        "UPDATE inventory_positions SET on_hand = MAX(on_hand, 4) "
        "WHERE sku = ? AND location_id IN ('WH-EU-MIL', 'WH-EU-RTM')",
        (sku("COR", "NER", "41"),),
    )

    # UC3 / demo-3: return of a EUR 690 pair delivered 12 days ago -> refund above threshold.
    s.order(
        "MV-10415",
        "CUST-0904",
        "FR",
        [Line(sku("ALT", "CUO", "39"))],
        15,
        "delivered",
        location="WH-EU-MIL",
        city="Bordeaux",
    )
    # UC3 bis: cheap pair (EUR 390) -> refund issued directly.
    s.order(
        "MV-10416",
        "CUST-0904",
        "FR",
        [Line(sku("LID", "BLU", "40"))],
        10,
        "delivered",
        location="WH-EU-MIL",
        city="Bordeaux",
    )
    # UC3 refusals: personalised Vela, and a pair delivered 45 days ago.
    s.order(
        "MV-10420",
        "CUST-0906",
        "IT",
        [Line(sku("VEL", "ARG", "41"), personalised=True)],
        14,
        "delivered",
        location="WH-EU-MIL",
        city="Milan",
    )
    s.order(
        "MV-10421",
        "CUST-0906",
        "IT",
        [Line(sku("BRE", "VER", "42"))],
        50,
        "delivered",
        location="WH-EU-MIL",
        city="Milan",
    )
    # US VIC order, two lines, pending at New Jersey (used by ops scenarios).
    s.order(
        "MV-10450",
        "CUST-0905",
        "US",
        [Line(sku("VEL", "NER", "40")), Line(sku("LID", "BIA", "41"))],
        0.5,
        "pending",
        location="WH-US-NJ",
        city="New York",
        shipping="express",
    )


STORY_IDS = {
    "MV-10482",
    "MV-10311",
    "MV-10377",
    "MV-10415",
    "MV-10416",
    "MV-10420",
    "MV-10421",
    "MV-10450",
}


def generate(path: str | Path, seed: int = SEED, now: datetime = DEFAULT_NOW) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = connect(path)
    create_schema(conn, now)
    rng = random.Random(seed)
    s = Seeder(conn, rng, now)
    conn.execute("BEGIN")
    s.products()
    s.locations_()
    s.inventory()
    customers = s.customers()
    story_orders(s)
    n = 0
    for i in range(1, N_ORDERS + 1):
        oid = f"MV-{10000 + i}"
        if oid in STORY_IDS:
            n += 1
            continue
        cid, country, _tier = rng.choice(customers)
        age = round(rng.uniform(0.05, 75), 2)
        stage = _stage_for_age(rng, age)
        lines = s.random_lines()
        channel = rng.choices(["web", "store", "wholesale"], [80, 15, 5])[0]
        shipping = "express" if rng.random() < 0.3 else "standard"
        ids = s.order(oid, cid, country, lines, age, stage, shipping=shipping, channel=channel)
        n += 1
        if stage == "delivered" and rng.random() < 0.08:
            s.add_return(
                oid,
                ids[0],
                rng.choice(["wrong_size", "changed_mind", "defective"]),
                refunded=age > 20,
                age_days=max(age - 6, 0.5),
            )
        if stage == "pending" and len(ids) > 1 and rng.random() < 0.2:
            ln = conn.execute(
                "SELECT o.sku, o.reserved_qty, f.location_id FROM order_lines o "
                "JOIN fulfilments f ON f.id = o.fulfilment_id WHERE o.id = ?",
                (ids[-1],),
            ).fetchone()
            conn.execute(
                "UPDATE inventory_positions SET reserved = reserved - ? WHERE sku = ? AND location_id = ?",
                (ln[1], ln[0], ln[2]),
            )
            conn.execute(
                "UPDATE order_lines SET status = 'cancelled', reserved_qty = 0 WHERE id = ?",
                (ids[-1],),
            )
            s.refresh_status(oid)
    conn.execute("COMMIT")
    conn.execute("VACUUM")
    conn.close()
    assert n == N_ORDERS
    return path
