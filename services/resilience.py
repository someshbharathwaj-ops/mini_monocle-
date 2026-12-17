import time
from threading import Lock
from typing import Callable, Tuple, Type, TypeVar

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    """Raised when a circuit breaker is open and blocking calls."""


class CircuitBreaker:
    """Thread-safe circuit breaker supporting closed, open, and half-open states."""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_seconds: float = 15.0):
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_seconds = max(0.5, recovery_timeout_seconds)
        self._lock = Lock()
        self._failures = 0
        self._state = "closed"
        self._opened_at = 0.0

    @property
    def state(self) -> str:
        with self._lock:
            if self._state == "open" and (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
                return "half_open"
            return self._state

    def allow_request(self) -> bool:
        with self._lock:
            if self._state == "closed":
                return True
            if self._state == "open":
                if (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
                    self._state = "half_open"
                    return True
                return False
            return True

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._state = "closed"

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.failure_threshold or self._state == "half_open":
                self._state = "open"
                self._opened_at = time.monotonic()


def retry_with_backoff(
    fn: Callable[[], T],
    max_retries: int = 2,
    base_delay_seconds: float = 0.1,
    backoff_factor: float = 2.0,
    retry_exceptions: Tuple[Type[BaseException], ...] = (Exception,),
) -> T:
    """Execute fn with configurable retries and exponential backoff."""
    attempts = max(1, max_retries + 1)
    last_exc: BaseException | None = None
    for attempt in range(attempts):
        try:
            return fn()
        except retry_exceptions as exc:
            last_exc = exc
            if attempt >= attempts - 1:
                break
            delay = base_delay_seconds * (backoff_factor ** attempt)
            if delay > 0:
                time.sleep(delay)
    assert last_exc is not None
    raise last_exc
