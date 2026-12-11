import logging
import pathlib
import sys
from collections.abc import Iterable
from functools import partial
from typing import Annotated

import typer
from anyio import Path

from mkpyinit.format import Formatter

from .async_wrapper import async_wrapper
from .error import AstError
from .error import ResolutionError
from .init_maker import InitMaker
from .result import ResultStatus

__all__ = ["app"]

eprint = partial(print, file=sys.stderr)
logger = logging.getLogger(__name__)


async def is_a_normal_import(path: Path):
    return (
        path.suffix == ".py"
        and "-" not in path.name
        and not path.name.startswith("_")
        and await path.is_file()
    )


app = typer.Typer()

OptionalListArg = Annotated[list[pathlib.Path] | None, typer.Argument()]


@app.command()
@async_wrapper
async def main(
    updated_python_files: OptionalListArg = None,
    all: bool = False,
    format: Formatter = Formatter.ruff,
    debug: bool = False,
):
    logging.basicConfig(level=logging.DEBUG if debug is True else logging.INFO)
    sources: Iterable[Path]

    if all:

        async def find_sources() -> set[Path]:
            paths: set[Path] = set()
            async for path in Path().glob("src/**/*.py"):
                if await is_a_normal_import(path):
                    paths.add(path)
            return paths

        sources = await find_sources()
    elif updated_python_files:
        sources = {
            Path(path)
            for path in updated_python_files
            if await is_a_normal_import(Path(path))
        }
    else:
        logger.error("neither Python source files nor --all specified.")
        raise typer.Abort()

    sources = {source.parent for source in sources}

    errors: list[AstError | ResolutionError] = []

    async for path, result in InitMaker(sources):
        name: str
        code: str

        name = str(path).ljust(72, ".")

        match result:
            case (ResultStatus.IGNORED, None):
                code = "Ignored"
            case (ResultStatus.SKIPPED, None):
                code = "Skipped"
            case (ResultStatus.SUCCESS, None):
                code = "Rebuilt"
            case (ResultStatus.FAILURE, error):
                errors.extend(error.excs)
                code = ".Failed"

        eprint(name + code)

    if format:
        await format.format_modules(sources)

    if not errors:
        return

    eprint("Additionally, the following errors were detected:")

    resolution_errors = 0

    for error in errors:
        if isinstance(error, ResolutionError):
            resolution_errors += 1
        else:
            eprint(error)

    if resolution_errors > 0:
        print()
        print("...and", resolution_errors, "resulting resolution errors.")

    raise typer.Abort()
