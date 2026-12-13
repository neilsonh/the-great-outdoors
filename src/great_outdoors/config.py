import os
from pathlib import Path

DATA = Path(os.environ.get("GREAT_OUTDOORS_DATA") or Path.home() / ".great-outdoors").expanduser()
CHROME_PROFILES = DATA / "chrome"
