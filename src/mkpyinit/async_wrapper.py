from collections.abc import Callable
from collections.abc import Coroutine
from functools import wraps
from typing import Any

import anyio
from evilfunctools import partial

__all__ = ["async_wrapper"]


def async_wrapper[**P, R](f: Callable[P, Coroutine[Any, Any, R]]) -> Callable[P, R]:  # pyright: ignore[reportExplicitAny]
    @wraps(f)
    def inner(*args: P.args, **kwargs: P.kwargs) -> R:
        return anyio.run(partial(f, *args, **kwargs))

    return inner
