import asyncio
import contextvars
import logging

from tortoise import Tortoise
from tortoise.connection import get_connection

log = logging.getLogger(__name__)

class Database:
    def __init__(self, path: str):
        self.path = path
        self.connected = False
        self._context: contextvars.Context | None = None

    async def connect(self) -> None:
        log.info("Initializing database")

        await Tortoise.init(
            config={
                "connections": {
                    "default": {
                        "engine": "tortoise.backends.sqlite",
                        "credentials": {"file_path": self.path},
                    },
                },
                "apps": {
                    "models": {
                        "models": [
                            "citizens.models",
                            "creative.models",
                            "farms.models",
                            "libs.key_value",
                            "macros.models",
                            "permissions.models",
                            "registration.models",
                            "taskboards.models",
                            "tracks.models",
                        ],
                        "default_connection": "default",
                    },
                },
            }
        )
        await Tortoise.generate_schemas(safe=True)

        connection = get_connection("default")
        await connection.execute_script("PRAGMA foreign_keys = ON; PRAGMA journal_mode = WAL;")
        await self._migrate()

        # Tortoise tracks open connections in a ContextVar. Remember a context that can see them, so close()
        # works from any task, including ones created before connect() such as the shutdown signal handler.
        self._context = contextvars.copy_context()
        self.connected = True

    async def close(self) -> None:
        if not self.connected:
            return
        try:
            # Closing from a context that can't see the connections would report success but leave
            # aiosqlite's non-daemon worker thread running, which keeps the process from exiting.
            await asyncio.get_running_loop().create_task(Tortoise.close_connections(), context=self._context)
            self.connected = False
            log.info("Database closed successfully")
        except Exception:
            log.exception("Error closing database")

    async def _migrate(self) -> None:
        """Run each schema/data migration once, tracked in SQLite's user_version."""
        connection = get_connection("default")
        version = (await connection.execute_query_dict("PRAGMA user_version"))[0]["user_version"]

        for target, migration in enumerate(MIGRATIONS, start=1):
            if version >= target:
                continue
            log.info("Running database migration %d (%s)", target, migration.__name__)
            await migration(connection)
            await connection.execute_script(f"PRAGMA user_version = {target};")


async def _columns(connection, table: str) -> set[str]:
    return {column["name"] for column in await connection.execute_query_dict(f"PRAGMA table_info({table})")}


async def _migration_legacy_values(connection) -> None:
    """Fix-ups from before the refactor. Used to run on every start; now runs once."""
    if "data" not in await _columns(connection, "citizens"):
        await connection.execute_script("ALTER TABLE citizens ADD COLUMN data TEXT NOT NULL DEFAULT '{}';")

    await connection.execute_script(
        """
            UPDATE citizens
            SET citizenship = 'PRIMARY_CITIZEN'
            WHERE citizenship = 'CITIZEN';

            UPDATE registrations
            SET citizenship_type = 'PRIMARY_CITIZEN'
            WHERE citizenship_type = 'CITIZEN';

            UPDATE registrations
            SET status = LOWER(status)
            WHERE status IN ('PENDING', 'ACCEPTED', 'REJECTED');

            UPDATE permissions
            SET level = CASE level
                WHEN 'DEFAULT' THEN 0
                WHEN 'MEMBERS' THEN 1
                WHEN 'MODS' THEN 2
                WHEN 'ADMINS' THEN 3
                WHEN 'OWNER' THEN 4
                WHEN 'PRIMARY_OWNER' THEN 5
                ELSE level
            END
            WHERE TYPEOF(level) = 'text';

            UPDATE group_permissions
            SET level = CASE level
                WHEN 'DEFAULT' THEN 0
                WHEN 'MEMBERS' THEN 1
                WHEN 'MODS' THEN 2
                WHEN 'ADMINS' THEN 3
                WHEN 'OWNER' THEN 4
                WHEN 'PRIMARY_OWNER' THEN 5
                ELSE level
            END
            WHERE TYPEOF(level) = 'text';

            UPDATE permission_exceptions
            SET level = CASE level
                WHEN 'DEFAULT' THEN 0
                WHEN 'MEMBERS' THEN 1
                WHEN 'MODS' THEN 2
                WHEN 'ADMINS' THEN 3
                WHEN 'OWNER' THEN 4
                WHEN 'PRIMARY_OWNER' THEN 5
                ELSE level
            END
            WHERE TYPEOF(level) = 'text';
            """
    )


async def _migration_citizenship_decay(connection) -> None:
    """Secondary citizens become Azorians (CITIZEN); add lock columns; seed activity from last_online."""
    columns = await _columns(connection, "citizens")
    if "citizenship_locked" not in columns:
        await connection.execute_script(
            "ALTER TABLE citizens ADD COLUMN citizenship_locked INT NOT NULL DEFAULT 0;"
        )
    if "citizenship_locked_until" not in columns:
        await connection.execute_script("ALTER TABLE citizens ADD COLUMN citizenship_locked_until TIMESTAMP;")

    await connection.execute_script(
        """
        UPDATE citizens
        SET citizenship = 'CITIZEN'
        WHERE citizenship = 'SECONDARY_CITIZEN';

        UPDATE registrations
        SET citizenship_type = 'CITIZEN'
        WHERE citizenship_type IN ('PRIMARY_CITIZEN', 'SECONDARY_CITIZEN');

        INSERT OR IGNORE INTO citizen_activity (citizen_id, day)
        SELECT id, DATE(last_online)
        FROM citizens
        WHERE last_online IS NOT NULL AND DATE(last_online) IS NOT NULL;
        """
    )


async def _migration_recruitments(connection) -> None:
    """Recruits used to be a bare counter per citizen. Backfill dated records from accepted registrations that
    named a recruiter, dated by their thread's creation (a Discord snowflake: ms since 2015 in the top bits)."""
    await connection.execute_script(
        """
        INSERT INTO recruitments (recruiter_id, recruit_name, recruited_at)
        SELECT citizens.id,
               registrations.in_game_name,
               ((CAST(json_extract(registrations.data, '$.thread_id') AS INTEGER) >> 22) + 1420070400000) / 1000
        FROM registrations
        JOIN citizens
            ON citizens.id = CAST(json_extract(registrations.data, '$.recruiter_citizen_id') AS INTEGER)
        WHERE registrations.status = 'accepted'
          AND json_extract(registrations.data, '$.thread_id') IS NOT NULL;
        """
    )


async def _migration_task_board_display(connection) -> None:
    """Board description and display options, added after task boards first shipped."""
    columns = await _columns(connection, "task_boards")
    if "description" not in columns:
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN description TEXT;")
    if "compact" not in columns:
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN compact INT NOT NULL DEFAULT 0;")
    if "show_interval" not in columns:
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN show_interval INT NOT NULL DEFAULT 1;")


async def _migration_plain_farmer_names(connection) -> None:
    """Names came from Kira with a backslash before underscores, so they didn't match the citizens."""
    await connection.execute_script(
        r"""
        UPDATE farm_completions
        SET player = REPLACE(player, '\', '')
        WHERE INSTR(player, '\');

        UPDATE farms
        SET additional_data = json_set(
            additional_data, '$.last_farmed_by', REPLACE(json_extract(additional_data, '$.last_farmed_by'), '\', '')
        )
        WHERE INSTR(json_extract(additional_data, '$.last_farmed_by'), '\');
        """
    )


async def _migration_recruit_link(connection) -> None:
    """Recruitments only had the recruit's name, which an edit of the citizen would break."""
    if "recruit_id" not in await _columns(connection, "recruitments"):
        await connection.execute_script(
            "ALTER TABLE recruitments ADD COLUMN recruit_id INT REFERENCES citizens (id) ON DELETE SET NULL;"
        )
    await connection.execute_script(
        """
        UPDATE recruitments
        SET recruit_id = (
            SELECT id FROM citizens WHERE citizens.in_game_name = recruitments.recruit_name COLLATE NOCASE LIMIT 1
        )
        WHERE recruit_id IS NULL;
        """
    )


async def _migration_one_off_tasks(connection) -> None:
    """One-off tasks, and whether a board's new repeating tasks start done."""
    if "start_done" not in await _columns(connection, "task_boards"):
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN start_done INT NOT NULL DEFAULT 0;")
    columns = await _columns(connection, "task_board_tasks")
    if "delete_after" not in columns:
        await connection.execute_script("ALTER TABLE task_board_tasks ADD COLUMN delete_after INT;")
    if "added_at" not in columns:
        await connection.execute_script("ALTER TABLE task_board_tasks ADD COLUMN added_at BIGINT NOT NULL DEFAULT 0;")


async def _migration_task_board_reposts(connection) -> None:
    """Letting everyone mark tasks done, and reposting a board below a conversation."""
    columns = await _columns(connection, "task_boards")
    if "open_marking" not in columns:
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN open_marking INT NOT NULL DEFAULT 0;")
    if "repost_after" not in columns:
        await connection.execute_script("ALTER TABLE task_boards ADD COLUMN repost_after INT;")


# Append only: a migration's position is its version number.
MIGRATIONS = (
    _migration_legacy_values,
    _migration_citizenship_decay,
    _migration_recruitments,
    _migration_task_board_display,
    _migration_plain_farmer_names,
    _migration_recruit_link,
    _migration_one_off_tasks,
    _migration_task_board_reposts,
)
