"""The wait on new package versions in pyproject.toml. check fails a wait under 7 days, or an exception that is not a
quoted package name dated no later than tomorrow, or a wait set in a table nested below [tool.uv], or a tracked uv.toml
or [tool.uv] in another tracked pyproject.toml, which uv can read instead. prune deletes each exception line the wait
has passed, which would otherwise hold its package back at its date."""

import re
import subprocess
import sys
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

# The one form of an exception line, so that check accepts only lines that prune can delete.
EXCEPTION = re.compile(r'^"([\w.-]+)" = "(\d{4}-\d\d-\d\d)T00:00:00Z".*\n?', re.MULTILINE)


def waits(value, where):
    """The dotted path of each wait setting in the table."""
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from waits(item, f"{where}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            inner = f"{where}.{key}"
            if key in ("exclude-newer", "exclude-newer-package"):
                yield inner
            yield from waits(item, inner)


path = Path("pyproject.toml")
text = path.read_text()
settings = tomllib.loads(text)["tool"]["uv"]
wait = int(settings["exclude-newer"].removesuffix(" days"))
today = datetime.now(UTC).date()

if sys.argv[1:] == ["prune"]:
    cutoff = str(today - timedelta(days=wait))
    path.write_text(EXCEPTION.sub(lambda line: "" if line[2] <= cutoff else line[0], text))
else:
    # Tracked files only, to skip ignored directories such as .venv.
    configs = subprocess.check_output(
        ["git", "ls-files", "-z", ":(glob)**/uv.toml", ":(glob)**/pyproject.toml"], text=True
    )
    others = [
        name
        for name in configs.split("\0")[:-1]
        if name != str(path)
        and (name.endswith("uv.toml") or "uv" in tomllib.loads(Path(name).read_text()).get("tool", {}))
    ]
    if others:
        sys.exit(f"set uv's settings only in the root pyproject.toml, not in {', '.join(others)}")
    extra = set(waits(settings, "tool.uv")) - {"tool.uv.exclude-newer", "tool.uv.exclude-newer-package"}
    if extra:
        sys.exit(f"pyproject.toml: set the wait only under [tool.uv], not at {', '.join(sorted(extra))}")
    dates = dict(EXCEPTION.findall(text))
    lines = {name: f"{date}T00:00:00Z" for name, date in dates.items()}
    tomorrow = str(today + timedelta(days=1))
    if wait < 7 or settings.get("exclude-newer-package", {}) != lines or any(d > tomorrow for d in dates.values()):
        sys.exit('pyproject.toml: keep exclude-newer at "7 days" or more, and see the comment on its exceptions')
