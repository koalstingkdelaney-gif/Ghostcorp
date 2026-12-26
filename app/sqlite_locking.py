"""Serialize use of one sqlite3 connection shared across worker threads.

FastAPI runs sync routes in a thread pool, and these stores open a single
connection with check_same_thread=False. A connection has one transaction, so
without a lock one thread's BEGIN or rollback swallows another thread's
statements. Decorated methods hold the instance's ``self._lock`` (an RLock, so
locked methods may call each other) for the whole call, results included.
"""
import functools


def locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper
