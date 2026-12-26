"""Rome: Total War for the tests that write: a mod folder in a temporary place that counts as
standing beside the installed game's ``data/``, so nothing goes near the game itself."""
import hashlib
from pathlib import Path

from tests import _realmod
from unittransfer import rome

_game_root = rome.game_root
#: temporary mod folders, and the install each counts as a mod of
_BESIDE = {}


def install():
    """The installed Rome, or None."""
    return next((p for p in sorted(_realmod.GAME_FOUND.parent.glob("Rome Total War*")) if rome.folders(p)), None) \
        if _realmod.GAME_FOUND else None


def beside(game: Path, folder: Path) -> Path:
    """``folder``, taken for a mod folder of ``game`` from here on."""
    _BESIDE[str(Path(folder)).lower()] = Path(game)
    rome.game_root = lambda root: _BESIDE.get(str(Path(root)).lower()) or _game_root(root)
    return Path(folder)


def state(folder: Path) -> dict:
    """Every file under ``folder`` by its bytes, to compare before and after."""
    return {p.relative_to(folder).as_posix(): hashlib.md5(p.read_bytes()).hexdigest() for p in Path(folder).rglob("*") if p.is_file()}
