import asyncio
import datetime
import json
import aiosqlite


class Database:
    def __init__(self, path):
        self.path, self.conn, self.lock = path, None, asyncio.Lock()

    async def open(self):
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute('PRAGMA journal_mode=WAL')
        await self.conn.execute('PRAGMA foreign_keys=ON')
        await self.conn.executescript('''
        CREATE TABLE IF NOT EXISTS counters(key TEXT PRIMARY KEY,value INTEGER);
        INSERT OR IGNORE INTO counters VALUES('ticket',0);
        CREATE TABLE IF NOT EXISTS tickets(ticket_no INTEGER PRIMARY KEY,channel_id INTEGER UNIQUE,guild_id INTEGER,opener_id INTEGER,opener_name TEXT,category TEXT,invoice_id TEXT,product TEXT,invoice_status TEXT,status TEXT,staff_status TEXT DEFAULT 'Unclaimed',claimed_by INTEGER,claimed_name TEXT,created_at TEXT,resolved_by INTEGER,closer_id INTEGER,replaced INTEGER DEFAULT 0,transcript TEXT);
        CREATE TABLE IF NOT EXISTS invoices(invoice_id TEXT PRIMARY KEY,email TEXT,discord_id TEXT,product TEXT,status TEXT,payload TEXT,verified_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS replacements(invoice_id TEXT PRIMARY KEY,marked_by INTEGER,marked_at TEXT DEFAULT CURRENT_TIMESTAMP,ticket_no INTEGER);
        CREATE TABLE IF NOT EXISTS claims(id INTEGER PRIMARY KEY AUTOINCREMENT,ticket_no INTEGER,staff_id INTEGER,claimed_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS staff(staff_id INTEGER PRIMARY KEY,available INTEGER DEFAULT 1,claim_baseline INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS staff_categories(staff_id INTEGER PRIMARY KEY,category_id INTEGER);
        CREATE TABLE IF NOT EXISTS owners(owner_id INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT,event TEXT,ticket_no INTEGER,actor TEXT,detail TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS ratings(ticket_no INTEGER PRIMARY KEY,opener_id INTEGER,score INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS transcripts(ticket_no INTEGER PRIMARY KEY,path TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY,value TEXT);
        ''')
        await self.conn.commit()
        # Upgrade legacy ticket/staff-unique claim table to per-assignment history.
        cur = await self.conn.execute('PRAGMA table_info(claims)')
        cols = await cur.fetchall(); await cur.close()
        if any(row['pk'] and row['name']=='ticket_no' for row in cols):
            await self.conn.execute('ALTER TABLE claims RENAME TO claims_legacy')
            await self.conn.execute('CREATE TABLE claims(id INTEGER PRIMARY KEY AUTOINCREMENT,ticket_no INTEGER,staff_id INTEGER,claimed_at TEXT DEFAULT CURRENT_TIMESTAMP)')
            await self.conn.execute('INSERT INTO claims(ticket_no,staff_id,claimed_at) SELECT ticket_no,staff_id,claimed_at FROM claims_legacy')
            await self.conn.execute('DROP TABLE claims_legacy'); await self.conn.commit()

    async def close(self):
        if self.conn:
            await self.conn.close()
            self.conn = None

    async def one(self, query, params=()):
        async with self.lock:
            cur = await self.conn.execute(query, params)
            row = await cur.fetchone()
            await cur.close()
            return dict(row) if row else None

    async def all(self, query, params=()):
        async with self.lock:
            cur = await self.conn.execute(query, params)
            rows = await cur.fetchall()
            await cur.close()
            return [dict(x) for x in rows]

    async def log(self, event, ticket_no=None, actor='', detail=''):
        async with self.lock:
            await self.conn.execute('INSERT INTO logs(event,ticket_no,actor,detail) VALUES(?,?,?,?)', (event, ticket_no, str(actor), str(detail)))
            await self.conn.commit()

    async def create_ticket(self, channel, guild, user, name, category, invoice='', product='', invstatus=''):
        async with self.lock:
            await self.conn.execute('BEGIN IMMEDIATE')
            cur = await self.conn.execute("SELECT 1 FROM tickets WHERE opener_id=? AND category=? AND ifnull(invoice_id,'')=ifnull(?,'') AND status NOT IN ('Closed','Archived')", (user, category, invoice))
            if await cur.fetchone():
                await self.conn.rollback()
                return None
            await self.conn.execute("UPDATE counters SET value=value+1 WHERE key='ticket'")
            cur = await self.conn.execute("SELECT value FROM counters WHERE key='ticket'")
            number = (await cur.fetchone())[0]
            await self.conn.execute("INSERT INTO tickets(ticket_no,channel_id,guild_id,opener_id,opener_name,category,invoice_id,product,invoice_status,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,'Open',?)", (number, channel, guild, user, name, category, invoice, product, invstatus, datetime.datetime.now(datetime.timezone.utc).isoformat()))
            await self.conn.commit()
            return number

    async def ticket(self, number): return await self.one('SELECT * FROM tickets WHERE ticket_no=?', (number,))
    async def by_channel(self, channel): return await self.one('SELECT * FROM tickets WHERE channel_id=?', (channel,))

    async def update(self, number, **values):
        if not values: return
        allowed = {'channel_id','status','staff_status','claimed_by','claimed_name','resolved_by','closer_id','replaced','transcript'}
        if set(values) - allowed: raise ValueError('Unsupported ticket field')
        async with self.lock:
            await self.conn.execute('UPDATE tickets SET '+','.join(k+'=?' for k in values)+' WHERE ticket_no=?', (*values.values(), number))
            await self.conn.commit()

    async def claim(self, number, staff_id, name):
        async with self.lock:
            await self.conn.execute('BEGIN IMMEDIATE')
            cur = await self.conn.execute('SELECT claimed_by,status FROM tickets WHERE ticket_no=?', (number,))
            row = await cur.fetchone()
            if not row or row['status'] in ('Closed','Archived') or (row['claimed_by'] and row['claimed_by'] != staff_id):
                await self.conn.rollback(); return False
            if row['claimed_by'] == staff_id:
                await self.conn.commit(); return True
            await self.conn.execute("UPDATE tickets SET claimed_by=?,claimed_name=?,staff_status='Claimed' WHERE ticket_no=?", (staff_id, name, number))
            await self.conn.execute('INSERT INTO claims(ticket_no,staff_id) VALUES(?,?)', (number, staff_id))
            await self.conn.execute('INSERT OR IGNORE INTO staff(staff_id) VALUES(?)', (staff_id,))
            await self.conn.commit()
            return True

    async def transfer(self, number, staff_id, name):
        async with self.lock:
            await self.conn.execute('BEGIN IMMEDIATE')
            cur = await self.conn.execute("SELECT status FROM tickets WHERE ticket_no=?", (number,))
            row = await cur.fetchone()
            if not row or row['status'] in ('Closed','Archived'):
                await self.conn.rollback(); return False
            await self.conn.execute("UPDATE tickets SET claimed_by=?,claimed_name=?,staff_status='Claimed' WHERE ticket_no=?", (staff_id,name,number))
            await self.conn.execute('INSERT INTO claims(ticket_no,staff_id) VALUES(?,?)', (number,staff_id))
            await self.conn.execute('INSERT OR IGNORE INTO staff(staff_id) VALUES(?)',(staff_id,))
            await self.conn.commit(); return True

    async def claim_count(self, staff_id):
        row = await self.one('SELECT COUNT(*) n FROM claims WHERE staff_id=?', (staff_id,))
        baseline = await self.one('SELECT claim_baseline FROM staff WHERE staff_id=?', (staff_id,))
        return max(0, row['n'] + ((baseline or {}).get('claim_baseline', 0)))

    async def reset_claims(self, staff_id):
        async with self.lock:
            await self.conn.execute('BEGIN IMMEDIATE')
            await self.conn.execute('INSERT OR IGNORE INTO staff(staff_id) VALUES(?)', (staff_id,))
            await self.conn.execute('UPDATE staff SET claim_baseline=-(SELECT COUNT(*) FROM claims WHERE staff_id=?) WHERE staff_id=?', (staff_id, staff_id))
            await self.conn.commit()

    async def replaced(self, invoice): return bool(await self.one('SELECT invoice_id FROM replacements WHERE invoice_id=?', (invoice,)))
    async def mark_replaced(self, invoice, actor, number=None):
        async with self.lock:
            try:
                await self.conn.execute('INSERT INTO replacements(invoice_id,marked_by,ticket_no) VALUES(?,?,?)', (invoice, actor, number))
                if number is not None: await self.conn.execute('UPDATE tickets SET replaced=1 WHERE ticket_no=?', (number,))
                await self.conn.commit(); return True
            except aiosqlite.IntegrityError:
                await self.conn.rollback(); return False

    async def save_invoice(self, invoice, email, discord_id, product, status, payload):
        async with self.lock:
            await self.conn.execute('INSERT OR REPLACE INTO invoices(invoice_id,email,discord_id,product,status,payload) VALUES(?,?,?,?,?,?)', (invoice, email, discord_id, product, status, json.dumps(payload)))
            await self.conn.commit()
    async def invoice(self, invoice): return await self.one('SELECT * FROM invoices WHERE invoice_id=?', (invoice,))
    async def list_tickets(self, where='', params=()): return await self.all('SELECT * FROM tickets '+where+' ORDER BY ticket_no DESC', params)

    async def set_rating(self, number, user, score):
        async with self.lock:
            await self.conn.execute('INSERT OR IGNORE INTO ratings(ticket_no,opener_id,score) VALUES(?,?,?)', (number,user,score)); await self.conn.commit()
    async def average(self, staff_id=None):
        query='SELECT AVG(r.score) avg,COUNT(*) count FROM ratings r JOIN tickets t ON t.ticket_no=r.ticket_no'
        return await self.one(query+(' WHERE t.claimed_by=?' if staff_id else ''), (staff_id,) if staff_id else ())
    async def staff_category(self, staff_id):
        row=await self.one('SELECT category_id FROM staff_categories WHERE staff_id=?',(staff_id,)); return row['category_id'] if row else None
    async def set_category(self, staff_id, category):
        async with self.lock: await self.conn.execute('INSERT OR REPLACE INTO staff_categories VALUES(?,?)',(staff_id,category)); await self.conn.commit()
    async def available(self, staff_id):
        row=await self.one('SELECT available FROM staff WHERE staff_id=?',(staff_id,)); return bool(row['available']) if row else True
    async def toggle_available(self, staff_id):
        async with self.lock:
            await self.conn.execute('INSERT OR IGNORE INTO staff(staff_id) VALUES(?)',(staff_id,)); await self.conn.execute('UPDATE staff SET available=1-available WHERE staff_id=?',(staff_id,)); await self.conn.commit()
        return await self.available(staff_id)
    async def owners(self): return [r['owner_id'] for r in await self.all('SELECT owner_id FROM owners')]
    async def owner(self, user, add=True):
        async with self.lock:
            if add: await self.conn.execute('INSERT OR IGNORE INTO owners VALUES(?)',(user,))
            else: await self.conn.execute('DELETE FROM owners WHERE owner_id=?',(user,))
            await self.conn.commit()
    async def save_transcript(self, number, path):
        async with self.lock:
            await self.conn.execute('INSERT OR REPLACE INTO transcripts(ticket_no,path) VALUES(?,?)',(number,path)); await self.conn.execute('UPDATE tickets SET transcript=? WHERE ticket_no=?',(path,number)); await self.conn.commit()

    async def staff_roles(self):
        return [int(r['value']) for r in await self.all("SELECT value FROM settings WHERE key LIKE 'staffrole:%'") if str(r['value']).isdigit()]
    async def add_staff_role(self, role_id):
        async with self.lock: await self.conn.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(f'staffrole:{role_id}',str(role_id))); await self.conn.commit()
    async def remove_staff_role(self, role_id):
        async with self.lock: await self.conn.execute('DELETE FROM settings WHERE key=?',(f'staffrole:{role_id}',)); await self.conn.commit()
