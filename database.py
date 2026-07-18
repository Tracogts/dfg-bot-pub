import aiosqlite

DB_NAME = "giveaways.db"

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS giveaways (
                message_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL,
                end_time INTEGER NOT NULL,
                prize TEXT NOT NULL,
                description TEXT NOT NULL,
                winners_count INTEGER NOT NULL,
                color INTEGER,
                bold_title INTEGER NOT NULL DEFAULT 1
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS participants (
                message_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (message_id, user_id)
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS pending_updates (
                message_id INTEGER PRIMARY KEY,
                channel_id INTEGER NOT NULL
            )
        ''')

        async with db.execute("PRAGMA table_info(giveaways)") as cursor:
            columns = {row[1] async for row in cursor}

        if "color" not in columns:
            await db.execute("ALTER TABLE giveaways ADD COLUMN color INTEGER")
        if "bold_title" not in columns:
            await db.execute("ALTER TABLE giveaways ADD COLUMN bold_title INTEGER NOT NULL DEFAULT 1")

        await db.commit()

async def add_giveaway(message_id: int, channel_id: int, end_time: int, prize: str, description: str, winners_count: int, color: int = None, bold_title: bool = True):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT INTO giveaways (message_id, channel_id, end_time, prize, description, winners_count, color, bold_title) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (message_id, channel_id, end_time, prize, description, winners_count, color, int(bold_title))
        )
        await db.commit()

async def add_participant(message_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(DB_NAME) as db:
        try:
            await db.execute(
                "INSERT INTO participants (message_id, user_id) VALUES (?, ?)",
                (message_id, user_id)
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

async def get_participants(message_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT user_id FROM participants WHERE message_id = ?", (message_id,)) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

async def get_participants_count(message_id: int) -> int:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM participants WHERE message_id = ?", (message_id,)) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else 0

async def get_ended_giveaways(current_time: int):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT message_id, channel_id, end_time, prize, description, winners_count, color, bold_title FROM giveaways WHERE end_time <= ?", (current_time,)) as cursor:
            return await cursor.fetchall()

async def get_all_active_giveaways():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT message_id, channel_id, end_time, prize, description, winners_count, color, bold_title FROM giveaways") as cursor:
            return await cursor.fetchall()

async def get_giveaway(message_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT message_id, channel_id, end_time, prize, description, winners_count, color, bold_title FROM giveaways WHERE message_id = ?", (message_id,)) as cursor:
            return await cursor.fetchone()

async def force_end_time(message_id: int, new_end_time: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("UPDATE giveaways SET end_time = ? WHERE message_id = ?", (new_end_time, message_id))
        await db.commit()

async def finish_giveaway(message_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM giveaways WHERE message_id = ?", (message_id,))
        await db.execute("DELETE FROM participants WHERE message_id = ?", (message_id,))
        await db.execute("DELETE FROM pending_updates WHERE message_id = ?", (message_id,))
        await db.commit()

async def mark_update_pending(message_id: int, channel_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute(
            "INSERT OR IGNORE INTO pending_updates (message_id, channel_id) VALUES (?, ?)",
            (message_id, channel_id)
        )
        await db.commit()

async def get_and_clear_pending_updates():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT message_id, channel_id FROM pending_updates") as cursor:
            rows = await cursor.fetchall()
        if rows:
            await db.execute("DELETE FROM pending_updates")
            await db.commit()
        return rows
