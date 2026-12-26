"""Run a command with stdout/stderr on a pseudo-terminal and relay it as plain lines.

stdin stays /dev/null, so rpm-ostree does not start a text-mode password agent (the desktop's
polkit dialog is used as before). Exits with the command's status.
"""
import fcntl
import os
import pty
import re
import select
import struct
import subprocess
import sys
import termios

# Cursor movement and line clearing separate redraws; colours and the rest are dropped.
_MOVE = re.compile(r"\x1b\[[0-9;]*[ABCDEFGHJK]")
_OTHER = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[=>78]")
_SPINNER = re.compile(r"^[\u2800-\u28ff|/\\-]\s+")


def emit(text):
    text = _SPINNER.sub("", _OTHER.sub("", text).strip())
    if text:
        print(text, flush=True)


def main(argv):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
                                env={**os.environ, "TERM": "xterm"})
    except OSError as e:
        print(f"error: {e}", flush=True)
        return 127
    os.close(slave)
    buf = b""
    while True:
        ready, _, _ = select.select([master], [], [], 0.3)
        if not ready:
            if buf:                      # a redraw without a newline: show it now
                emit(buf.decode("utf-8", "replace"))
                buf = b""
            continue
        try:
            chunk = os.read(master, 4096)
        except OSError:                  # EIO: the command closed the terminal
            break
        if not chunk:
            break
        parts = re.split(rb"[\r\n]", buf + chunk)
        buf = parts.pop()
        for part in parts:
            for piece in _MOVE.split(part.decode("utf-8", "replace")):
                emit(piece)
    emit(_MOVE.sub(" ", buf.decode("utf-8", "replace")))
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
