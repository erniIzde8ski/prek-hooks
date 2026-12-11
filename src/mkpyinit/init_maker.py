import logging
import re
from collections.abc import AsyncGenerator
from collections.abc import Iterable
from typing import TypeVar

import anyio
from anyio import Path

from .error import AstError
from .error import Errors
from .error import ResolutionError
from .export_declarations import extract_export_declarations
from .patterns import pattern_literals
from .patterns import patterns
from .result import Result
from .result import ResultStatus

logger = logging.getLogger(__name__)

T = TypeVar("T")

__all__ = ["InitMaker", "InitResult"]

InitResult = Result[None, Errors[AstError | ResolutionError]]


class InitMaker:
    """Makes `__init__.py` files for a set of directories."""

    _results: dict[Path, InitResult]
    _resolved: dict[Path, anyio.Event]

    def __init__(self, dirs: Iterable[Path]) -> None:
        self._dirs: tuple[Path, ...] = tuple(dirs)
        self._results = {}
        self._resolved = {dir: anyio.Event() for dir in self._dirs}

    @staticmethod
    async def __find_relative_imports(dir: Path) -> AsyncGenerator[tuple[Path, str]]:
        """Finds relative imports within a module."""
        async_dir = anyio.Path(dir)
        async for async_path in async_dir.iterdir():
            path = Path(async_path)
            if (
                await async_path.is_dir()
                and re.match(patterns.PythonImportModule, path.name)
                and await anyio.Path(path / "__init__.py").exists()
            ):
                yield (path / "__init__.py", path.name)
            elif (
                await async_path.is_file()
                and re.match(patterns.PythonImportFile, path.name) is not None
            ):
                yield (path, path.name.removesuffix(path.suffix))

    @staticmethod
    def __sort_key(s: str) -> tuple[bool, str]:
        return (not s.isupper(), s)

    @classmethod
    def __generate_template_text(cls, import_module_data: dict[str, list[str]]) -> str:
        """Generate the `__all__ = [...]`, `from .foo import bar` text."""
        export_names: list[str] = []
        import_froms: list[str] = []

        sort_key = cls.__sort_key
        import_module_names = sorted(import_module_data, key=sort_key)

        for mod_name in import_module_names:
            import_values = sorted(import_module_data[mod_name], key=sort_key)

            if not import_values:
                continue

            export_names.extend(import_module_data[mod_name])

            import_from = f"from .{mod_name} import " + ", ".join(import_values)
            import_froms.append(import_from)

        export_names.sort(key=sort_key)
        export_names_stmt = "__all__ = [" + ", ".join(repr(i) for i in export_names) + "]"

        res = (
            pattern_literals.DirectiveTemplateStart,
            "",
            export_names_stmt,
            "",
            *import_froms,
            "",
            pattern_literals.DirectiveTemplateClose,
        )

        return "\n".join(res)

    async def __generate_init_file(self, dir: Path) -> InitResult:
        imports: dict[str, list[str]] = {}
        errors: Errors[AstError | ResolutionError] = Errors()

        async for path, import_module_name in self.__find_relative_imports(dir):
            # resolve dependencies on other things that should be updated
            if path.name == "__init__.py":
                resolved = self._resolved.get(path.parent)
                if resolved is not None:
                    logger.debug(
                        f"{dir.name}: waiting on resolution of {import_module_name}"
                    )
                    await resolved.wait()
                    task_code, _ = self._results[path.parent]
                    if task_code == ResultStatus.FAILURE:
                        errors.append(ResolutionError())
                        continue

            res = await extract_export_declarations(path)
            match res:
                case (ResultStatus.SUCCESS, import_values):
                    imports[import_module_name] = import_values
                case (ResultStatus.FAILURE, error):
                    errors.append(error)
                case (ResultStatus.IGNORED, _):
                    # module had an explicit ignore directive
                    pass
                case (ResultStatus.SKIPPED, _):
                    logger.warning(
                        f"missing `__all__` attribute or {pattern_literals.DirectiveIgnore} directive in {path}"
                    )
            logger.debug(f"{dir.name}: scanned {import_module_name}")

        if errors:
            result = (ResultStatus.FAILURE, errors)
            self._results[dir] = result
            self._resolved[dir].set()
            return result

        init_path = dir / "__init__.py"
        template_text = self.__generate_template_text(imports)
        ainit_path = anyio.Path(init_path)

        if not await ainit_path.exists():
            _ = await ainit_path.write_text(template_text)
            result = (ResultStatus.SKIPPED, None)
            self._results[dir] = result
            self._resolved[dir].set()
            return result
        else:
            old_file_text = await ainit_path.read_text()
            old_file_lines = iter(old_file_text.splitlines())
            new_file_lines: list[str] = []

            for line in old_file_lines:
                stripped = line.strip()
                if re.match(patterns.DirectiveTemplateStart, stripped):
                    break
                elif re.match(patterns.DirectiveIgnore, stripped):
                    result = (ResultStatus.IGNORED, None)
                    self._results[dir] = result
                    self._resolved[dir].set()
                    return result
                else:
                    new_file_lines.append(line)

            new_file_lines.append(template_text)

            for line in old_file_lines:
                if re.match(patterns.DirectiveTemplateClose, line.strip()):
                    break

            new_file_lines.extend(old_file_lines)
            new_file_text = "\n".join(new_file_lines)
            if old_file_text == new_file_text:
                result = (ResultStatus.SKIPPED, None)
                self._results[dir] = result
                self._resolved[dir].set()
                return result
            else:
                _ = await ainit_path.write_text(new_file_text)
                result = (ResultStatus.SUCCESS, None)
                self._results[dir] = result
                self._resolved[dir].set()
                return result

    async def __aiter__(self) -> AsyncGenerator[tuple[Path, InitResult]]:
        async with anyio.create_task_group() as task_group:
            for dir in self._dirs:
                _ = task_group.start_soon(self.__generate_and_resolve, dir)

        for path in self._dirs:
            yield (path, self._results[path])

    async def __generate_and_resolve(self, dir: Path) -> None:
        try:
            _ = await self.__generate_init_file(dir)
        finally:
            if dir not in self._results:
                self._results[dir] = (ResultStatus.FAILURE, Errors())
            self._resolved[dir].set()
