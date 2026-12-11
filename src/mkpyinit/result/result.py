from typing import Literal

from .result_status import ResultStatus

__all__ = ["Empty", "Err", "Ok", "Result"]

type _Result[Rs: ResultStatus, T] = tuple[Rs, T]

type Ok[T] = _Result[Literal[ResultStatus.SUCCESS], T]
type Err[E: Exception] = _Result[Literal[ResultStatus.FAILURE], E]
type Empty = _Result[Literal[ResultStatus.IGNORED, ResultStatus.SKIPPED], None]

type Result[T, E: Exception] = Ok[T] | Err[E] | Empty
