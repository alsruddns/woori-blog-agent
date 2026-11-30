"""Start one local service with redirected logs and no Windows console."""

import json
import os
import subprocess
import sys
from pathlib import Path


def windows_command(executable: str, arguments: list[str]) -> str:
    rendered = []
    for index, argument in enumerate(arguments):
        text = subprocess.list2cmdline([argument])
        if index == 0 and os.path.isabs(argument) and not text.startswith('"'):
            text = '"' + text + '"'
        rendered.append(text)
    return '"' + executable + '" ' + " ".join(rendered)


def main() -> None:
    request_path = Path(sys.argv[1])
    request = json.loads(request_path.read_text(encoding="utf-8-sig"))
    arguments = list(request["arguments"])
    # Lifecycle ownership checks bind workers to this exact, quoted venv path.
    # list2cmdline normally omits quotes when a path contains no spaces.
    if os.name == "nt":
        command = windows_command(request["executable"], arguments)
    else:
        command = [request["executable"], *arguments]
    with open(request["stdout"], "wb") as stdout, open(request["stderr"], "wb") as stderr:
        process = subprocess.Popen(
            command, executable=request["executable"],
            cwd=request["cwd"], stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    request_path.write_text(json.dumps({"pid": process.pid}), encoding="utf-8")


if __name__ == "__main__":
    main()
