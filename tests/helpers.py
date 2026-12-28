import tempfile
import unittest
from pathlib import Path

from libs.database import Database


def temp_db_path(test: unittest.TestCase) -> str:
    folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    test.addCleanup(folder.cleanup)
    return str(Path(folder.name) / "test.db")


async def temp_database(test: unittest.IsolatedAsyncioTestCase) -> None:
    """Connects to an empty database, until the test is over."""
    db = Database(temp_db_path(test))
    await db.connect()
    test.addAsyncCleanup(db.close)
