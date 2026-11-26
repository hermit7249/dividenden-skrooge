import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "dividenden_manager_skrooge" / "dividends.db"


class Database:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self._migrate_schema()
        self._seed_demo_data()

    def _init_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT UNIQUE NOT NULL,
                isin TEXT NOT NULL,
                name TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                sector TEXT NOT NULL,
                country TEXT NOT NULL,
                currency TEXT NOT NULL,
                price REAL NOT NULL,
                yield_pct REAL NOT NULL,
                frequency TEXT NOT NULL,
                pay_months TEXT NOT NULL,
                ter_pct REAL DEFAULT 0.0,
                broker TEXT DEFAULT 'Scalable Capital',
                depot_name TEXT DEFAULT '',
                in_portfolio INTEGER DEFAULT 0,
                shares REAL DEFAULT 0.0,
                avg_buy_price REAL DEFAULT 0.0,
                next_pay_date TEXT DEFAULT '',
                description TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS dividends (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                asset_name TEXT NOT NULL,
                frequency TEXT DEFAULT 'Quartalsweise',
                ex_date TEXT NOT NULL,
                pay_date TEXT NOT NULL,
                status TEXT NOT NULL,
                shares REAL NOT NULL,
                gross_amount REAL NOT NULL,
                currency TEXT NOT NULL,
                fx_to_eur REAL NOT NULL,
                tax_total REAL NOT NULL,
                net_eur REAL NOT NULL,
                broker TEXT NOT NULL,
                depot_name TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS brokers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                fee_eur REAL DEFAULT 0.99,
                country TEXT DEFAULT 'Deutschland',
                sort_order INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS news_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                url TEXT NOT NULL,
                sort_order INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS depots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                broker TEXT NOT NULL,
                depot_type TEXT DEFAULT 'Analyse / Beobachtung',
                currency TEXT DEFAULT 'EUR',
                note TEXT DEFAULT '',
                sort_order INTEGER DEFAULT 0
            );
            """
        )
        self.conn.commit()

    def _migrate_schema(self):
        asset_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(assets)").fetchall()}
        if "depot_name" not in asset_cols:
            self.conn.execute("ALTER TABLE assets ADD COLUMN depot_name TEXT DEFAULT ''")
        if "description" not in asset_cols:
            self.conn.execute("ALTER TABLE assets ADD COLUMN description TEXT DEFAULT ''")
        if "sort_order" not in asset_cols:
            self.conn.execute("ALTER TABLE assets ADD COLUMN sort_order INTEGER DEFAULT 0")

        div_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(dividends)").fetchall()}
        if "depot_name" not in div_cols:
            self.conn.execute("ALTER TABLE dividends ADD COLUMN depot_name TEXT DEFAULT ''")
        if "frequency" not in div_cols:
            self.conn.execute("ALTER TABLE dividends ADD COLUMN frequency TEXT DEFAULT 'Quartalsweise'")
        if "sort_order" not in div_cols:
            self.conn.execute("ALTER TABLE dividends ADD COLUMN sort_order INTEGER DEFAULT 0")

        depots = {
            r["broker"]: r["name"]
            for r in self.conn.execute("SELECT name, broker FROM depots").fetchall()
        }

        for row in self.conn.execute("SELECT id, broker, depot_name FROM assets").fetchall():
            if not (row["depot_name"] or "").strip():
                b = (row["broker"] or "").strip()
                mapped = (
                    depots.get(b)
                    or (
                        "Interne Box"
                        if "donovia" in b.lower() or "intern" in b.lower()
                        else f"{b} Depot"
                    )
                )
                self.conn.execute(
                    "UPDATE assets SET depot_name = ? WHERE id = ?", (mapped, row["id"])
                )

        for row in self.conn.execute("SELECT id, broker, depot_name FROM dividends").fetchall():
            if not (row["depot_name"] or "").strip():
                b = (row["broker"] or "").strip()
                mapped = (
                    depots.get(b)
                    or (
                        "Interne Box"
                        if "donovia" in b.lower() or "intern" in b.lower()
                        else f"{b} Depot"
                    )
                )
                self.conn.execute(
                    "UPDATE dividends SET depot_name = ? WHERE id = ?", (mapped, row["id"])
                )

        self.conn.commit()

    def _seed_demo_data(self):
        cur = self.conn.cursor()
        if cur.execute("SELECT COUNT(*) FROM brokers").fetchone()[0] == 0:
            brokers = [
                ("Scalable Capital", 0.99, "Deutschland", 1),
                ("ING", 4.90, "Deutschland", 2),
                ("Trade Republic", 1.00, "Deutschland", 3),
                ("Consorsbank", 3.95, "Deutschland", 4),
                ("Donovia Broker", 0.00, "Intern", 5),
                ("Interne Box", 0.00, "Intern", 6),
            ]
            cur.executemany(
                "INSERT OR IGNORE INTO brokers (name, fee_eur, country, sort_order) VALUES (?, ?, ?, ?)",
                brokers,
            )

        if cur.execute("SELECT COUNT(*) FROM depots").fetchone()[0] == 0:
            depots_seed = [
                ("Donovia Depot", "Donovia Broker", "Analyse / Beobachtung", "EUR", "Zum Beobachten & Analysieren vor dem echten Kauf", 1),
                ("Interne Box", "Interne Box", "Interne Box", "EUR", "Flexibler interner Bereich zum Sammeln und Testen", 2),
                ("Scalable Depot", "Scalable Capital", "Echt-Depot", "EUR", "Haupt-Sparplan & Dividenden", 3),
                ("ING Depot", "ING", "Echt-Depot", "EUR", "Langfrist-Positionen", 4),
            ]
            cur.executemany(
                "INSERT OR IGNORE INTO depots (name, broker, depot_type, currency, note, sort_order) VALUES (?, ?, ?, ?, ?, ?)",
                depots_seed,
            )

        if cur.execute("SELECT COUNT(*) FROM news_sources").fetchone()[0] == 0:
            news_items = [
                ("Yahoo Finance", "https://finance.yahoo.com", 1),
                ("wallstreet:online.de", "https://www.wallstreet-online.de", 2),
                ("Finanznachrichten.de", "https://www.finanznachrichten.de", 3),
                ("EODHD", "https://eodhd.com/financial-apis", 4),
            ]
            cur.executemany(
                "INSERT OR IGNORE INTO news_sources (name, url, sort_order) VALUES (?, ?, ?)",
                news_items,
            )

        if cur.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 0:
            assets = [
                ("O", "US7561091049", "Realty Income Corp.", "Aktie", "Immobilien", "USA", "USD", 56.40, 5.4, "Monatlich", "01,02,03,04,05,06,07,08,09,10,11,12", 0.0, "Scalable Capital", "Scalable Depot", 1, 45.0, 51.20, "2026-12-15", "US-REIT mit Fokus auf einzelhandelsnahe Gewerbeimmobilien und monatlicher Ausschüttung.", 1),
                ("VHYL", "IE00B8GKDB10", "Vanguard FTSE All-World High Dividend Yield ETF", "ETF", "Breit gestreut", "Irland", "EUR", 61.80, 3.6, "Quartalsweise", "03,06,09,12", 0.29, "ING", "ING Depot", 1, 60.0, 55.00, "2026-12-22", "Weltweit gestreuter Dividenden-ETF (ohne REITs) mit quartalsweiser Ausschüttung.", 2),
                ("ALV.DE", "DE0008404005", "Allianz SE", "Aktie", "Versicherungen", "Deutschland", "EUR", 292.50, 4.7, "Jährlich", "05", 0.0, "ING", "ING Depot", 1, 12.0, 235.00, "2027-05-08", "Deutscher Versicherungs- und Asset-Management-Konzern mit jährlicher Hauptversammlung.", 3),
                ("JEPQ", "US46654Q1031", "JPMorgan Nasdaq Equity Premium Income ETF", "ETF", "Technologie / Income", "USA", "USD", 54.10, 8.9, "Monatlich", "01,02,03,04,05,06,07,08,09,10,11,12", 0.35, "Trade Republic", "Trade Republic Depot", 1, 35.0, 52.00, "2026-12-05", "Income-ETF auf Nasdaq-100-Werte mit Covered-Call-Strategie und monatlicher Zahlung.", 4),
                ("MSFT", "US5949181045", "Microsoft Corp.", "Aktie", "Technologie", "USA", "USD", 425.00, 0.7, "Quartalsweise", "03,06,09,12", 0.0, "Scalable Capital", "Scalable Depot", 0, 0.0, 0.0, "2026-12-11", "Cloud-, Software- und KI-Konzern mit kontinuierlichem Dividendenwachstum.", 5),
                ("TDIV.AS", "NL0011683594", "VanEck Morningstar Developed Markets Dividend Leaders ETF", "ETF", "Breit gestreut", "Niederlande", "EUR", 37.90, 4.1, "Quartalsweise", "02,05,08,11", 0.38, "ING", "ING Depot", 0, 0.0, 0.0, "2026-11-28", "ETF auf dividendenstarke Unternehmen entwickelter Märkte mit quartalsweiser Ausschüttung.", 6),
                ("NOVO-B.CO", "DK0062498333", "Novo Nordisk A/S", "Aktie", "Gesundheit", "Dänemark", "DKK", 745.00, 1.5, "Halbjährlich", "03,08", 0.0, "Consorsbank", "Consorsbank Depot", 0, 0.0, 0.0, "2027-03-25", "Dänischer Pharmakonzern mit Schwerpunkt Diabetes und Adipositas.", 7),
            ]
            cur.executemany(
                """
                INSERT INTO assets (
                    ticker, isin, name, asset_type, sector, country, currency,
                    price, yield_pct, frequency, pay_months, ter_pct, broker, depot_name,
                    in_portfolio, shares, avg_buy_price, next_pay_date, description, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                assets,
            )

        if cur.execute("SELECT COUNT(*) FROM dividends").fetchone()[0] == 0:
            divs = [
                ("O", "Realty Income Corp.", "Monatlich", "2026-10-01", "2026-10-15", "Erhalten", 45.0, 11.85, "USD", 0.92, 3.82, 7.08, "Scalable Capital", "Scalable Depot", 1),
                ("O", "Realty Income Corp.", "Monatlich", "2026-11-02", "2026-11-16", "Erhalten", 45.0, 11.90, "USD", 0.92, 3.83, 7.12, "Scalable Capital", "Scalable Depot", 2),
                ("VHYL", "Vanguard FTSE All-World High Dividend Yield ETF", "Quartalsweise", "2026-09-17", "2026-09-24", "Erhalten", 60.0, 34.20, "EUR", 1.00, 6.26, 27.94, "ING", "ING Depot", 3),
                ("JEPQ", "JPMorgan Nasdaq Equity Premium Income ETF", "Monatlich", "2026-10-01", "2026-10-04", "Erhalten", 35.0, 14.10, "USD", 0.92, 4.54, 8.43, "Trade Republic", "Trade Republic Depot", 4),
                ("O", "Realty Income Corp.", "Monatlich", "2026-12-01", "2026-12-15", "Geplant", 45.0, 11.90, "USD", 0.92, 3.83, 7.12, "Scalable Capital", "Scalable Depot", 5),
                ("VHYL", "Vanguard FTSE All-World High Dividend Yield ETF", "Quartalsweise", "2026-12-17", "2026-12-22", "Geplant", 60.0, 35.40, "EUR", 1.00, 6.48, 28.92, "ING", "ING Depot", 6),
            ]
            cur.executemany(
                """
                INSERT INTO dividends (
                    ticker, asset_name, frequency, ex_date, pay_date, status, shares,
                    gross_amount, currency, fx_to_eur, tax_total, net_eur, broker, depot_name, sort_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                divs,
            )

        defaults = {
            "base_currency": "EUR",
            "data_source": "Yahoo Finance",
            "auto_sync": "Manuell",
            "abgeltungssteuer_pct": "25.0",
            "soli_pct": "5.5",
            "freibetrag_eur": "1000.0",
            "skrooge_export_dir": str(Path.home() / "Dokumente"),
            "dash_show_kpis": "1",
            "dash_show_chart": "1",
            "dash_show_table": "1",
        }
        for k, v in defaults.items():
            cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
        self.conn.commit()

    def ensure_depot_and_broker(
        self,
        depot_name: str,
        broker_name: str = "",
        depot_type: str = "Interne Box",
        currency: str = "EUR",
        note: str = "",
    ) -> tuple[str, str]:
        d_clean = (depot_name or "").strip()
        b_clean = (broker_name or "").strip()
        if not d_clean and not b_clean:
            d_clean = "Interne Box"
        if not b_clean:
            b_clean = "Interne Box" if "intern" in d_clean.lower() else d_clean
        if not d_clean:
            d_clean = "Interne Box" if "intern" in b_clean.lower() else f"{b_clean} Depot"

        self.add_broker(b_clean)
        self.add_depot(
            name=d_clean,
            broker=b_clean,
            depot_type=depot_type or "Interne Box",
            currency=currency or "EUR",
            note=note,
        )
        return d_clean, b_clean

    def get_assets(self, only_portfolio: bool = False):
        if only_portfolio:
            return self.conn.execute(
                "SELECT * FROM assets WHERE in_portfolio = 1 ORDER BY sort_order ASC, id ASC"
            ).fetchall()
        return self.conn.execute(
            "SELECT * FROM assets ORDER BY in_portfolio DESC, sort_order ASC, id ASC"
        ).fetchall()

    def get_asset_by_ticker(self, ticker: str):
        return self.conn.execute(
            "SELECT * FROM assets WHERE UPPER(ticker) = UPPER(?)", (ticker,)
        ).fetchone()

    def park_in_portfolio(
        self,
        asset_id: int,
        shares: float = 10.0,
        avg_buy_price: float | None = None,
        depot_name: str = "",
        broker: str = "",
    ):
        row = self.conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if not row:
            return
        new_shares = (float(row["shares"] or 0.0) + shares) if row["in_portfolio"] else shares
        buy_price = float(
            avg_buy_price if avg_buy_price is not None else (row["avg_buy_price"] or row["price"])
        )

        target_broker = (broker or row["broker"] or "Interne Box").strip()
        target_depot = (depot_name or row["depot_name"] or "").strip()
        if target_depot or broker:
            target_depot, target_broker = self.ensure_depot_and_broker(
                target_depot, target_broker, depot_type="Interne Box"
            )
        elif not target_depot:
            target_depot = (
                "Interne Box"
                if "donovia" in target_broker.lower() or "intern" in target_broker.lower()
                else f"{target_broker} Depot"
            )

        self.conn.execute(
            """
            UPDATE assets
            SET in_portfolio = 1, shares = ?, avg_buy_price = ?, broker = ?, depot_name = ?
            WHERE id = ?
            """,
            (new_shares, buy_price, target_broker, target_depot, asset_id),
        )
        self.conn.commit()

    def set_portfolio_status(self, asset_id: int, in_portfolio: int):
        self.conn.execute("UPDATE assets SET in_portfolio = ? WHERE id = ?", (in_portfolio, asset_id))
        self.conn.commit()

    def update_asset(self, asset_id: int, data: dict):
        broker = str(data.get("broker") or "Interne Box").strip()
        depot_name = str(data.get("depot_name") or "").strip()
        if depot_name or data.get("broker"):
            depot_name, broker = self.ensure_depot_and_broker(
                depot_name, broker, depot_type="Interne Box"
            )
        else:
            depot_name = (
                "Interne Box"
                if "donovia" in broker.lower() or "intern" in broker.lower()
                else f"{broker} Depot"
            )

        self.conn.execute(
            """
            UPDATE assets
            SET ticker = ?, isin = ?, name = ?, asset_type = ?, sector = ?,
                country = ?, currency = ?, price = ?, yield_pct = ?, frequency = ?,
                pay_months = ?, ter_pct = ?, broker = ?, depot_name = ?, shares = ?,
                avg_buy_price = ?, next_pay_date = ?, description = ?, in_portfolio = ?
            WHERE id = ?
            """,
            (
                str(data["ticker"]).upper(),
                data["isin"],
                data["name"],
                data["asset_type"],
                data["sector"],
                data["country"],
                data["currency"],
                float(data["price"]),
                float(data["yield_pct"]),
                data["frequency"],
                data["pay_months"],
                float(data["ter_pct"]),
                broker,
                depot_name,
                float(data["shares"]),
                float(data["avg_buy_price"]),
                data["next_pay_date"],
                data.get("description", ""),
                int(data.get("in_portfolio", 1)),
                asset_id,
            ),
        )
        self.conn.commit()

    def delete_asset(self, asset_id: int):
        self.conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        self.conn.commit()

    def add_custom_asset(self, data: dict):
        max_ord = self.conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM assets").fetchone()[0]
        broker = str(data.get("broker") or "Interne Box").strip()
        depot_name = str(data.get("depot_name") or "").strip()
        depot_name, broker = self.ensure_depot_and_broker(
            depot_name, broker, depot_type="Interne Box"
        )

        self.conn.execute(
            """
            INSERT OR REPLACE INTO assets (
                ticker, isin, name, asset_type, sector, country, currency,
                price, yield_pct, frequency, pay_months, ter_pct, broker, depot_name,
                in_portfolio, shares, avg_buy_price, next_pay_date, description, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(data["ticker"]).upper(),
                data["isin"],
                data["name"],
                data["asset_type"],
                data["sector"],
                data["country"],
                data["currency"],
                float(data["price"]),
                float(data["yield_pct"]),
                data["frequency"],
                data["pay_months"],
                float(data["ter_pct"]),
                broker,
                depot_name,
                int(data.get("in_portfolio", 1)),
                float(data["shares"]),
                float(data["avg_buy_price"]),
                data["next_pay_date"],
                data.get("description", ""),
                max_ord + 1,
            ),
        )
        self.conn.commit()

    def swap_order(self, table: str, id_a: int, id_b: int):
        if table not in ("assets", "dividends", "brokers", "depots", "news_sources"):
            return
        ra = self.conn.execute(f"SELECT id, sort_order FROM {table} WHERE id = ?", (id_a,)).fetchone()
        rb = self.conn.execute(f"SELECT id, sort_order FROM {table} WHERE id = ?", (id_b,)).fetchone()
        if not ra or not rb:
            return
        oa, ob = int(ra["sort_order"] or 0), int(rb["sort_order"] or 0)
        if oa == ob:
            oa, ob = id_b, id_a
        self.conn.execute(f"UPDATE {table} SET sort_order = ? WHERE id = ?", (ob, id_a))
        self.conn.execute(f"UPDATE {table} SET sort_order = ? WHERE id = ?", (oa, id_b))
        self.conn.commit()

    def get_dividends(self):
        return self.conn.execute(
            "SELECT * FROM dividends ORDER BY sort_order ASC, pay_date DESC, id DESC"
        ).fetchall()

    def add_dividend(self, d: dict):
        max_ord = self.conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM dividends").fetchone()[0]
        broker = str(d.get("broker") or "Interne Box").strip()
        depot_name = str(d.get("depot_name") or "").strip()
        if depot_name or d.get("broker"):
            depot_name, broker = self.ensure_depot_and_broker(
                depot_name, broker, depot_type="Interne Box"
            )
        else:
            depot_name = (
                "Interne Box"
                if "donovia" in broker.lower() or "intern" in broker.lower()
                else f"{broker} Depot"
            )

        self.conn.execute(
            """
            INSERT INTO dividends (
                ticker, asset_name, frequency, ex_date, pay_date, status, shares,
                gross_amount, currency, fx_to_eur, tax_total, net_eur, broker, depot_name, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(d["ticker"]).upper(),
                d["asset_name"],
                d.get("frequency", "Quartalsweise"),
                d["ex_date"],
                d["pay_date"],
                d["status"],
                float(d["shares"]),
                float(d["gross_amount"]),
                d["currency"],
                float(d["fx_to_eur"]),
                float(d["tax_total"]),
                float(d["net_eur"]),
                broker,
                depot_name,
                max_ord + 1,
            ),
        )
        self.conn.commit()

    def update_dividend(self, div_id: int, d: dict):
        broker = str(d.get("broker") or "Interne Box").strip()
        depot_name = str(d.get("depot_name") or "").strip()
        if depot_name or d.get("broker"):
            depot_name, broker = self.ensure_depot_and_broker(
                depot_name, broker, depot_type="Interne Box"
            )
        else:
            depot_name = (
                "Interne Box"
                if "donovia" in broker.lower() or "intern" in broker.lower()
                else f"{broker} Depot"
            )

        self.conn.execute(
            """
            UPDATE dividends
            SET ticker = ?, asset_name = ?, frequency = ?, ex_date = ?, pay_date = ?,
                status = ?, shares = ?, gross_amount = ?, currency = ?, fx_to_eur = ?,
                tax_total = ?, net_eur = ?, broker = ?, depot_name = ?
            WHERE id = ?
            """,
            (
                str(d["ticker"]).upper(),
                d["asset_name"],
                d.get("frequency", "Quartalsweise"),
                d["ex_date"],
                d["pay_date"],
                d["status"],
                float(d["shares"]),
                float(d["gross_amount"]),
                d["currency"],
                float(d["fx_to_eur"]),
                float(d["tax_total"]),
                float(d["net_eur"]),
                broker,
                depot_name,
                div_id,
            ),
        )
        self.conn.commit()

    def delete_dividend(self, div_id: int):
        self.conn.execute("DELETE FROM dividends WHERE id = ?", (div_id,))
        self.conn.commit()

    def get_brokers(self):
        return self.conn.execute("SELECT * FROM brokers ORDER BY sort_order ASC, id ASC").fetchall()

    def add_broker(self, name: str, fee_eur: float = 0.99, country: str = "Deutschland"):
        clean = (name or "").strip()
        if not clean:
            return
        max_ord = self.conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM brokers").fetchone()[0]
        self.conn.execute(
            "INSERT OR IGNORE INTO brokers (name, fee_eur, country, sort_order) VALUES (?, ?, ?, ?)",
            (clean, float(fee_eur), country.strip(), max_ord + 1),
        )
        self.conn.commit()

    def delete_broker(self, broker_id: int):
        self.conn.execute("DELETE FROM brokers WHERE id = ?", (broker_id,))
        self.conn.commit()

    def get_settings(self) -> dict:
        return {
            r["key"]: r["value"]
            for r in self.conn.execute("SELECT key, value FROM settings").fetchall()
        }

    def save_settings(self, updates: dict):
        for k, v in updates.items():
            self.conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (k, str(v)),
            )
        self.conn.commit()

    def get_news_sources(self):
        return self.conn.execute(
            "SELECT * FROM news_sources ORDER BY sort_order ASC, id ASC"
        ).fetchall()

    def add_news_source(self, name: str, url: str):
        max_ord = self.conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM news_sources"
        ).fetchone()[0]
        self.conn.execute(
            "INSERT OR REPLACE INTO news_sources (name, url, sort_order) VALUES (?, ?, ?)",
            (name.strip(), url.strip(), max_ord + 1),
        )
        self.conn.commit()

    def delete_news_source(self, source_id: int):
        self.conn.execute("DELETE FROM news_sources WHERE id = ?", (source_id,))
        self.conn.commit()

    def get_depots(self):
        return self.conn.execute(
            "SELECT * FROM depots ORDER BY sort_order ASC, id ASC"
        ).fetchall()

    def add_depot(
        self,
        name: str,
        broker: str,
        depot_type: str = "Analyse / Beobachtung",
        currency: str = "EUR",
        note: str = "",
    ):
        clean_name = (name or "").strip()
        if not clean_name:
            return
        clean_broker = (broker or clean_name).strip()
        max_ord = self.conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) FROM depots"
        ).fetchone()[0]
        self.conn.execute(
            """
            INSERT OR IGNORE INTO depots (name, broker, depot_type, currency, note, sort_order)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                clean_name,
                clean_broker,
                depot_type.strip(),
                currency.strip(),
                note.strip(),
                max_ord + 1,
            ),
        )
        self.conn.commit()

    def update_depot(
        self,
        depot_id: int,
        name: str,
        broker: str,
        depot_type: str = "Analyse / Beobachtung",
        currency: str = "EUR",
        note: str = "",
    ):
        self.conn.execute(
            """
            UPDATE depots
            SET name = ?, broker = ?, depot_type = ?, currency = ?, note = ?
            WHERE id = ?
            """,
            (
                name.strip(),
                broker.strip(),
                depot_type.strip(),
                currency.strip(),
                note.strip(),
                int(depot_id),
            ),
        )
        self.conn.commit()

    def delete_depot(self, depot_id: int):
        self.conn.execute("DELETE FROM depots WHERE id = ?", (int(depot_id),))
        self.conn.commit()
