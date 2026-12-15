"""Lightweight HTTP client for the TheirStack Jobs & Billing APIs."""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


THEIRSTACK_BASE_URL = "https://api.theirstack.com"


class TheirStackApiError(RuntimeError):
    """Raised when TheirStack returns an HTTP or network error."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


@dataclass
class CreditBalanceResult:
    credits_remaining: int | None
    plan_name: str
    raw: dict[str, Any]


@dataclass
class SearchJobsResult:
    jobs: list[dict[str, Any]]
    credits_charged: int | None
    credits_remaining: int | None


def _parse_int_header(headers: Any, name: str) -> int | None:
    if not headers:
        return None
    raw = headers.get(name)
    if raw is None:
        return None
    try:
        return int(str(raw).strip())
    except (ValueError, TypeError):
        return None


class TheirStackClient:
    """Stateless client wrapping TheirStack REST endpoints."""

    def __init__(self, base_url: str = THEIRSTACK_BASE_URL, timeout: int = 25) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _request_json(
        self,
        method: str,
        path: str,
        api_key: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], Any]:
        if not api_key or not api_key.strip():
            raise TheirStackApiError("TheirStack API key is missing.", status_code=400)

        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {api_key.strip()}",
            "Accept": "application/json",
            "User-Agent": "JobHQ/1.0",
        }
        data: bytes | None = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw_body = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_body) if raw_body.strip() else {}
                return (parsed if isinstance(parsed, dict) else {"data": parsed}), resp.headers
        except urllib.error.HTTPError as exc:
            body_text = ""
            try:
                body_text = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            detail = self._extract_error_detail(body_text) or exc.reason or f"HTTP {exc.code}"
            retry_after = _parse_int_header(exc.headers, "Retry-After") or _parse_int_header(
                exc.headers, "RateLimit-Reset"
            )
            if exc.code == 401:
                raise TheirStackApiError(
                    "Invalid TheirStack API key. Check your credentials.",
                    status_code=401,
                ) from exc
            if exc.code in (402, 403):
                raise TheirStackApiError(
                    f"TheirStack credit or plan limit reached: {detail}",
                    status_code=402,
                ) from exc
            if exc.code == 429:
                wait_hint = f" Retry after {retry_after}s." if retry_after else ""
                raise TheirStackApiError(
                    f"TheirStack rate limit exceeded.{wait_hint}",
                    status_code=429,
                    retry_after=retry_after,
                ) from exc
            raise TheirStackApiError(
                f"TheirStack API error ({exc.code}): {detail}",
                status_code=exc.code if 400 <= exc.code < 500 else 502,
            ) from exc
        except urllib.error.URLError as exc:
            raise TheirStackApiError(
                f"Could not reach TheirStack API: {exc.reason}",
                status_code=502,
            ) from exc
        except (TimeoutError, json.JSONDecodeError) as exc:
            raise TheirStackApiError(
                f"Invalid response from TheirStack API: {exc}",
                status_code=502,
            ) from exc

    @staticmethod
    def _extract_error_detail(body_text: str) -> str:
        if not body_text.strip():
            return ""
        try:
            parsed = json.loads(body_text)
            if isinstance(parsed, dict):
                err = parsed.get("error") or parsed.get("detail") or parsed.get("message")
                if isinstance(err, dict):
                    return str(err.get("message") or err.get("description") or err)
                if err:
                    return str(err)
        except ValueError:
            pass
        return body_text.strip()[:240]

    def get_credit_balance(self, api_key: str) -> CreditBalanceResult:
        """Fetch live credit balance (0 credits)."""
        data, _ = self._request_json("GET", "/v0/billing/credit-balance", api_key)
        credits_val: int | None = None
        if isinstance(data.get("api_credits"), (int, float)):
            total_api = int(data["api_credits"])
            used_api = int(data.get("used_api_credits") or 0)
            credits_val = max(0, total_api - used_api)
        else:
            remaining = data.get("api_credits_remaining")
            if remaining is None:
                remaining = data.get("credits_remaining")
            if remaining is None:
                remaining = data.get("remaining_credits")
            if remaining is None and isinstance(data.get("api_credits"), dict):
                remaining = data["api_credits"].get("remaining")
            try:
                credits_val = int(remaining) if remaining is not None else None
            except (ValueError, TypeError):
                credits_val = None
        plan_name = str(data.get("plan_name") or data.get("plan") or "").strip()
        return CreditBalanceResult(credits_remaining=credits_val, plan_name=plan_name, raw=data)

    def count_jobs(self, api_key: str, payload: dict[str, Any]) -> int:
        """Preview matching job count without fetching full job records."""
        data, _ = self._request_json("POST", "/v1/jobs/search/count", api_key, payload=payload)
        count_keys = ("total_results", "total_jobs", "count", "total", "jobs_count", "matching_jobs")
        containers: list[dict[str, Any]] = [data]
        for nested_key in ("metadata", "data", "result"):
            nested = data.get(nested_key)
            if isinstance(nested, dict):
                containers.append(nested)
        for container in containers:
            for key in count_keys:
                if key in container and container[key] is not None:
                    try:
                        return max(0, int(container[key]))
                    except (ValueError, TypeError):
                        pass
        return 0

    def search_jobs(self, api_key: str, payload: dict[str, Any]) -> SearchJobsResult:
        """Fetch matching jobs (1 credit per job returned; 0 if empty)."""
        data, headers = self._request_json("POST", "/v1/jobs/search", api_key, payload=payload)
        raw_jobs = data.get("data")
        jobs = [item for item in raw_jobs if isinstance(item, dict)] if isinstance(raw_jobs, list) else []
        credits_charged = _parse_int_header(headers, "X-Credits-Charged")
        credits_remaining = _parse_int_header(headers, "X-Credits-Remaining")
        return SearchJobsResult(
            jobs=jobs,
            credits_charged=credits_charged,
            credits_remaining=credits_remaining,
        )
