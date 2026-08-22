import logging

from tortoise import Tortoise
from tortoise.connection import get_connection

log = logging.getLogger(__name__)

class Database:
    def __init__(self, path: str):
        self.path = path
        self.connected = False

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
                            "farms.models",
                            "libs.key_value",
                            "permissions.models",
                            "registration.models",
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
        await self._ensure_legacy_columns()
        await self._normalize_legacy_values()

        self.connected = True

    async def close(self) -> None:
        try:
            if self.connected:
                await Tortoise.close_connections()
                self.connected = False
            log.info("Database closed successfully")
        except Exception:
            log.exception("Error closing database")

    async def _ensure_legacy_columns(self) -> None:
        connection = get_connection("default")
        columns = await connection.execute_query_dict("PRAGMA table_info(citizens)")
        if "data" not in {column["name"] for column in columns}:
            await connection.execute_script("ALTER TABLE citizens ADD COLUMN data TEXT NOT NULL DEFAULT '{}';")

    async def _normalize_legacy_values(self) -> None:
        connection = get_connection("default")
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
