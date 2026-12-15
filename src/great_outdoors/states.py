import tomllib
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "states"
PLATFORMS_WITHOUT_SCRIPT = {"inntopia"}


@cache
def all_states(folder=FOLDER):
    return tuple(tomllib.loads(p.read_text()) | {"file": p.name} for p in sorted(Path(folder).glob("*.toml")))


def systems(platform, folder=FOLDER):
    return {
        s["key"]: s | {"state": state["code"]}
        for state in all_states(folder)
        for s in state.get("systems", [])
        if s["platform"] == platform and s.get("collect", True)
    }
