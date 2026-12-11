from collections.abc import Iterable
from enum import StrEnum
from enum import auto

from anyio import Path
from anyio import run_process

__all__ = ["Formatter"]


class Formatter(StrEnum):
    none = auto()
    ruff = auto()
    black = auto()
    isort = auto()

    def __bool__(self):
        return self is not self.none

    async def format_modules(self, paths: Iterable[Path]) -> None:
        fps = [str(path) for path in paths]
        match self:
            case self.ruff:
                p2 = await run_process(("ruff", "format", "--", *fps))
                p1 = await run_process(
                    ("ruff", "check", "--select", "I", "--fix", "--", *fps)
                )
                p1.check_returncode()
                p2.check_returncode()
            case self.black | self.isort:
                raise NotImplementedError(f"{self} is not implemented yet")
            case self.none:
                return
