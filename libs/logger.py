import inspect
import logging


def get_caller_logger(depth: int = 1) -> logging.Logger:
    frame = inspect.currentframe()

    try:
        caller = frame

        for _ in range(depth + 1):
            if caller is None:
                return logging.getLogger("__main__")

            caller = caller.f_back

        return logging.getLogger(caller.f_globals.get("__name__", "__main__"))
    finally:
        del frame
