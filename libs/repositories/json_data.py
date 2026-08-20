import json
from dataclasses import asdict, fields, is_dataclass
from typing import TypeVar

T = TypeVar("T")


def dataclass_to_json(data: object) -> str:
    if not is_dataclass(data):
        raise TypeError("Expected a dataclass instance.")
    return json.dumps(asdict(data))


def dataclass_from_json(model: type[T], value: str) -> T:
    raw_data = json.loads(value) if value else {}
    field_names = {field.name for field in fields(model)}
    data = {key: raw_data[key] for key in field_names if key in raw_data}
    return model(**data)


async def ensure_column(conn, table: str, column: str, definition: str) -> None:
    cursor = await conn.execute(f"PRAGMA table_info({table})")
    columns = {row["name"] for row in await cursor.fetchall()}
    if column not in columns:
        await conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
