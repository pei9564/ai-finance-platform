"""Serialize browser tests across Linux worktrees on a shared workstation."""
import fcntl
import os
from pathlib import Path
import sys


def check_memory(meminfo, minimum):
    fields = dict(line.split(':', 1) for line in meminfo.splitlines() if ':' in line)
    available = int(fields['MemAvailable'].split()[0]) // 1024
    print(f'Available RAM {available} MiB, test minimum {minimum} MiB', flush=True)
    if available < minimum:
        raise SystemExit('Insufficient RAM. Use the hosted E2E workflow or free resources first.')


def main():
    with (Path.home() / '.finance-browser-test.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another finance browser test is running.') from None
        check_memory(Path('/proc/meminfo').read_text(), int(os.getenv('FINANCE_TEST_MIN_MIB', '4096')))
        os.set_inheritable(lock.fileno(), True)
        os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == '__main__':
    main()
