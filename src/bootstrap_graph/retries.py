"""Host-controlled retries; SDK retries remain disabled."""
import math
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime


@dataclass
class RetryPolicy:
    api_retries: int = 2
    retry_initial_delay: float = 1.0
    retry_max_delay: float = 30.0

    def validate(self):
        if type(self.api_retries) is not int or self.api_retries < 0:
            raise ValueError("api_retries must be a nonnegative integer")
        for name in ("retry_initial_delay", "retry_max_delay"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")
        if self.retry_max_delay < self.retry_initial_delay:
            raise ValueError("retry_max_delay must be at least retry_initial_delay")
        return self

    def delay(self, number, random_value, server_delay=None):
        try:
            ceiling = min(self.retry_max_delay, math.ldexp(self.retry_initial_delay, number - 1))
        except OverflowError:
            ceiling = self.retry_max_delay
        # Equal jitter keeps retries apart without forcing a full-ceiling wait.
        return max(ceiling * (0.5 + 0.5 * random_value), server_delay or 0)


def classify(error):
    from openai import APIConnectionError, APIStatusError
    if isinstance(error, APIConnectionError):
        return True, None
    if isinstance(error, APIStatusError):
        status = error.status_code
        quota = getattr(error, "code", None) == "insufficient_quota"
        return not quota and (status in (408, 409, 429) or 500 <= status <= 599), status
    return False, None


def retry_after(error, now):
    response = getattr(error, "response", None)
    if response is None:
        return None
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        seconds = float(value)
    except (ValueError, TypeError):
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            seconds = max(0, date.timestamp() - now)
        except (ValueError, TypeError, OverflowError):
            return None
    return seconds if math.isfinite(seconds) and seconds >= 0 else None
