"""Editable Enter-to-submit terminal input, with an optional inactivity timeout."""
import codecs
import os
import select
import subprocess
import sys
import termios
import time


def ask_human(question, timeout=0, stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    print(f"\n{question}", file=stdout, flush=True)
    if not stdin.isatty():
        return {"status": "unavailable", "answer": None}
    if timeout == 0:
        print("Type your answer and press Enter. Ctrl-D on an empty line skips.", file=stdout, flush=True)
        try:
            if stdin is sys.stdin and stdout is sys.stdout:
                try:
                    import readline  # Standard editing; no history file is written.
                except ImportError:
                    pass
                answer = input("> ")
            elif stdout.isatty():
                # Bash readline uses the terminal on stderr even when stdout is
                # a JSON pipe. This fixed script reads text; it never executes it.
                descriptor = stdin.fileno()
                original = termios.tcgetattr(descriptor)
                try:
                    result = subprocess.run(
                        ["/bin/bash", "--noprofile", "--norc", "-c",
                         'IFS= read -er -p "> " answer || exit 1\nprintf "%s" "$answer"'],
                        stdin=stdin, stdout=subprocess.PIPE, stderr=stdout, text=True,
                        env={"LANG": "C.UTF-8", "TERM": os.environ.get("TERM", "dumb"),
                             "INPUTRC": "/dev/null"},
                        cwd="/", close_fds=True, check=False)
                finally:
                    termios.tcsetattr(descriptor, termios.TCSANOW, original)
                if result.returncode == 1:
                    return {"status": "unavailable", "answer": None}
                if result.returncode != 0:
                    raise RuntimeError(f"Terminal input exited with status {result.returncode}")
                answer = result.stdout
            else:
                print("> ", file=stdout, end="", flush=True)
                line = stdin.readline()
                if not line:
                    return {"status": "unavailable", "answer": None}
                answer = line.rstrip("\r\n")
            return {"status": "answered", "answer": answer}
        except EOFError:
            return {"status": "unavailable", "answer": None}
    print(f"Waiting {timeout:g}s for typing to begin; press Enter to send.", file=stdout, flush=True)
    descriptor = stdin.fileno()
    original = termios.tcgetattr(descriptor)
    settings = termios.tcgetattr(descriptor)
    settings[3] &= ~(termios.ICANON | termios.ECHO)
    settings[6][termios.VMIN] = 1
    settings[6][termios.VTIME] = 0
    deadline = time.monotonic() + timeout
    data = []
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    started = False
    try:
        termios.tcsetattr(descriptor, termios.TCSANOW, settings)
        while True:
            wait = None if started else max(0, deadline - time.monotonic())
            if not select.select([descriptor], [], [], wait)[0]:
                print("\nNo response.", file=stdout, flush=True)
                return {"status": "timeout", "answer": None}
            char = os.read(descriptor, 1)
            if not char or char == b"\x04":
                return {"status": "unavailable", "answer": None}
            started = True
            if char in (b"\n", b"\r"):
                print(file=stdout, flush=True)
                return {"status": "answered", "answer": "".join(data)}
            if char in (b"\x7f", b"\x08"):
                if data:
                    data.pop()
                    print("\b \b", file=stdout, end="", flush=True)
            else:
                text = decoder.decode(char)
                if text:
                    data.append(text)
                    print(text, file=stdout, end="", flush=True)
    finally:
        termios.tcsetattr(descriptor, termios.TCSANOW, original)
