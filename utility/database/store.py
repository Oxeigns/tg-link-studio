import asyncio, aiosqlite, time
from datetime import datetime, timezone

def today():
    return datetime.now(timezone.utc).date().isoformat()

class Store:
    def __init__(self,path):
        self.path=path
        self.lock=asyncio.Lock()

    async def open(self):
        self.db=await aiosqlite.connect(self.path,isolation_level=None)
        self.db.row_factory=aiosqlite.Row
        await self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT,last_seen INTEGER,banned INTEGER DEFAULT 0,tier TEXT DEFAULT 'Free',blocked INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS username_idx ON users(username);
        CREATE TABLE IF NOT EXISTS daily_usage(uid INTEGER,day TEXT,n INTEGER,PRIMARY KEY(uid,day));
        CREATE TABLE IF NOT EXISTS tiers(name TEXT PRIMARY KEY,quota INTEGER,mb INTEGER);
        INSERT OR IGNORE INTO tiers VALUES ('Free',15,10),('VIP',100,20);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value INTEGER);
        CREATE TABLE IF NOT EXISTS channels(chat TEXT PRIMARY KEY,url TEXT);
        CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,uid INTEGER,day TEXT,mode TEXT,state TEXT,created INTEGER);
        CREATE INDEX IF NOT EXISTS job_idx ON jobs(uid,created);
        """)
        for row in await self.all("SELECT id FROM jobs WHERE state='queued'"):
            await self.finish(row['id'],False)
        await self.write("DELETE FROM jobs WHERE created<?",(int(time.time())-2592000,))

    async def all(self,sql,args=()):
        async with self.lock:
            return await self.db.execute_fetchall(sql,args)

    async def one(self,sql,args=()):
        rows=await self.all(sql,args)
        return rows[0] if rows else None

    async def write(self,sql,args=()):
        async with self.lock:
            await self.db.execute(sql,args)

    async def touch(self,uid,name):
        await self.write("""INSERT INTO users(id,username,last_seen) VALUES(?,?,?)
            ON CONFLICT(id) DO UPDATE SET username=excluded.username,last_seen=excluded.last_seen,blocked=0""",
            (uid,name.lower(),int(time.time())))
        return await self.profile(uid)

    async def profile(self,uid):
        return await self.one("""SELECT u.*,t.quota,t.mb,COALESCE(d.n,0) used FROM users u JOIN tiers t ON u.tier=t.name
            LEFT JOIN daily_usage d ON d.uid=u.id AND d.day=? WHERE u.id=?""",(today(),uid))

    async def reserve(self,jid,uid,mode,quota,gap):
        async with self.lock:
            db=self.db
            day=today()
            now=int(time.time())
            await db.execute('BEGIN IMMEDIATE')
            try:
                if await db.execute_fetchall('SELECT 1 FROM jobs WHERE id=?',(jid,)):
                    return 'Already received.'
                if await db.execute_fetchall("SELECT 1 FROM jobs WHERE uid=? AND (state='queued' OR created>?)",(uid,now-gap)):
                    return 'Please wait for your current task or cooldown.'
                row=await db.execute_fetchall('SELECT n FROM daily_usage WHERE uid=? AND day=?',(uid,day))
                if row and row[0][0]>=quota: return 'Daily limit reached. Resets at midnight UTC.'
                await db.execute('INSERT INTO daily_usage VALUES(?,?,1) ON CONFLICT(uid,day) DO UPDATE SET n=n+1',(uid,day))
                await db.execute("INSERT INTO jobs VALUES(?,?,? ,?,'queued',?)",(jid,uid,day,mode,now))
                await db.commit()
            finally:
                if db.in_transaction: await db.rollback()

    async def finish(self,jid,ok):
        async with self.lock:
            await self.db.execute('BEGIN IMMEDIATE')
            try:
                if not ok:
                    await self.db.execute("""UPDATE daily_usage SET n=max(0,n-1) WHERE (uid,day) IN
                        (SELECT uid,day FROM jobs WHERE id=? AND state='queued')""",(jid,))
                await self.db.execute("UPDATE jobs SET state=? WHERE id=? AND state='queued'",('done' if ok else 'failed',jid))
                await self.db.commit()
            finally:
                if self.db.in_transaction: await self.db.rollback()
