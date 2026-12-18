"""contracts/contracts.json 기반 검증과 개요 경로(JSON Pointer) 검사."""
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

from .config import ROOT

CONTRACT_DIR = ROOT / "contracts"


@lru_cache(maxsize=None)
def load_json(name: str):
    return json.loads((CONTRACT_DIR / name).read_text(encoding="utf8"))


@lru_cache(maxsize=None)
def _validator(name: str) -> Draft202012Validator:
    defs = load_json("contracts.json")["$defs"]
    return Draft202012Validator({"$defs": defs, "$ref": "#/$defs/" + name})


def check(name: str, payload) -> None:
    """계약 위반 시 jsonschema.ValidationError."""
    _validator(name).validate(payload)


def describe(err: ValidationError) -> str:
    where = "/".join(str(p) for p in err.absolute_path) or "(root)"
    return f"{where}: {err.message}"[:300]


def path_exists(outline: dict, path: str) -> bool:
    """path가 이 개요에 실제로 존재하는지 확인한다."""
    parts = path.strip("/").split("/")
    key, rest = parts[0], parts[1:]
    if key not in outline:
        return False
    if key in ("claim", "counterargument", "rebuttal"):
        return not rest
    items = outline[key]
    if not rest:
        return True
    if not rest[0].isdigit() or int(rest[0]) >= len(items):
        return False
    if len(rest) == 1:
        return True
    return key == "evidence" and rest[1:] == ["text"]


def source_ids_of(team: dict) -> set:
    return {s["id"] for s in team["sources"]}
