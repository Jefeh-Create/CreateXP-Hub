"""Cross-process, cooperative database maintenance lease.

All compatible Studio servers and maintenance tools must hold this lease.
SQLite transactions separately prevent simultaneous active SQLite writers.
"""
from pathlib import Path
import os


class DatabaseBusy(RuntimeError):
    pass


class DatabaseLease:
    def __init__(self, database):
        self.path = Path(str(Path(database).resolve()) + ".studio-lock")
        self.file = None

    def acquire(self):
        self.file = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.file.seek(0, 2)
                if self.file.tell() == 0:
                    self.file.write(b"0")
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            self.file.close()
            self.file = None
            raise DatabaseBusy("Studio database is in use; stop the service and other maintenance first") from error
        return self

    def close(self):
        if self.file is not None:
            self.file.close()
            self.file = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.close()
