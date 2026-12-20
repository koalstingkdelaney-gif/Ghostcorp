import sqlite3

from app.store import Store


def test_legacy_email_required_database_migrates_without_losing_leads_or_proposals(tmp_path):
    path = str(tmp_path / "legacy.db")
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE, city TEXT DEFAULT '', vertical TEXT DEFAULT '',
                service TEXT DEFAULT '', source_url TEXT DEFAULT '', source TEXT DEFAULT '',
                score INTEGER DEFAULT 0, score_reasons TEXT DEFAULT '[]',
                status TEXT DEFAULT 'ready', audit TEXT DEFAULT '', created_at TEXT DEFAULT ''
            );
            CREATE TABLE proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL,
                package TEXT NOT NULL, total_upfront_usd INTEGER NOT NULL,
                monthly_usd INTEGER NOT NULL, body TEXT NOT NULL,
                status TEXT DEFAULT 'draft', created_at TEXT DEFAULT ''
            );
            INSERT INTO leads(id,name,email,city,service)
            VALUES(7,'Legacy Shop','owner@example.org','Connersville','AI Website');
            INSERT INTO proposals(lead_id,package,total_upfront_usd,monthly_usd,body)
            VALUES(7,'AI Website',499,0,'Existing proposal');
        """)
    store = Store(path)
    lead = store.lead(7)
    assert lead["email"] == "owner@example.org"
    assert lead["name"] == "Legacy Shop"
    assert lead["contact_permission"] == "not_recorded"
    assert store.proposals()[0]["body"] == "Existing proposal"
    assert store.add_lead({"name": "Phone Only Prospect", "city": "Connersville",
        "source_url": "https://www.openstreetmap.org/node/1",
        "public_phone": "(765) 555-0123", "contact_permission": "not_recorded"}) == "added"
    assert next(row for row in store.leads() if row["name"] == "Phone Only Prospect")["email"] is None
    store.conn.close()


def test_existing_suppression_still_blocks_email_and_partial_indexes_dedupe(tmp_path):
    store = Store(str(tmp_path / "new.db"))
    store.suppress("blocked@example.org", "opt-out")
    assert store.add_lead({"name": "Blocked", "email": "blocked@example.org",
        "source_url": "https://example.org"}) == "suppressed"
    item = {"name": "No Email Business", "city": "Connersville",
        "source_url": "https://www.openstreetmap.org/node/9", "prospect_key": "same-key"}
    assert store.add_lead(item) == "added"
    assert store.add_lead({**item, "source_url": "https://www.openstreetmap.org/way/9"}) == "duplicate"
    store.conn.close()
