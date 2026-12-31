"""The wait on new package versions in pyproject.toml. check fails a wait under 7 days, an exception that is not a
quoted package name dated no later than tomorrow, a wait set in any table other than [tool.uv], or a uv.toml, which
uv reads in place of [tool.uv]. prune deletes each exception line the wait has passed, which would otherwise hold its
package back at its date."""

import re
import sys
import tomllib
from datetime import UTC, datetime, timedelta
from pathlib import Path

# The one form of an exception line, so that check accepts only lines that prune can delete.
EXCEPTION = re.compile(r'^"([\w.-]+)" = "(\d{4}-\d\d-\d\d)T00:00:00Z".*\n?', re.MULTILINE)


def waits(value, where=""):
    """The dotted path of each wait setting in the file."""
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from waits(item, f"{where}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            inner = f"{where}.{key}".lstrip(".")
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
    if Path("uv.toml").exists():
        sys.exit("uv.toml: remove it, set uv's settings under [tool.uv] in pyproject.toml")
    extra = set(waits(tomllib.loads(text))) - {"tool.uv.exclude-newer", "tool.uv.exclude-newer-package"}
    if extra:
        sys.exit(f"pyproject.toml: set the wait only under [tool.uv], not at {', '.join(sorted(extra))}")
    dates = dict(EXCEPTION.findall(text))
    lines = {name: f"{date}T00:00:00Z" for name, date in dates.items()}
    tomorrow = str(today + timedelta(days=1))
    if wait < 7 or settings.get("exclude-newer-package", {}) != lines or any(d > tomorrow for d in dates.values()):
        sys.exit('pyproject.toml: keep exclude-newer at "7 days" or more, and see the comment on its exceptions')
