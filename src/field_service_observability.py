"""Field-service observability workflow and a small Infrai HTTP client."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://api.infrai.cc"


class InfraiError(RuntimeError):
    """A business response represented by Infrai's envelope."""

    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    """One-key client for the two calls used by this example."""

    def __init__(self, key: str | None = None, opener: Callable[..., Any] = urlopen):
        self.key = key or os.environ["INFRAI_API_KEY"]
        self.opener = opener

    def call(self, method: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        request = Request(
            f"{BASE_URL}{path}",
            data=body,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        for attempt in range(4):
            try:
                with self.opener(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except HTTPError as exc:
                status = exc.code
                raw = exc.read()
            except URLError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
                continue

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error") or {}
                raise InfraiError(detail.get("code", "REQUEST_REJECTED"), detail, status)
            if status == 429:
                if attempt == 3:
                    raise InfraiError("RATE_LIMITED", envelope, status)
                time.sleep(2**attempt)
                continue
            if status >= 500:
                if attempt == 3:
                    raise RuntimeError(f"Infrai service status {status}")
                time.sleep(2**attempt)
                continue
            return envelope.get("data") or {}
        raise RuntimeError("request did not complete")

    def capture(self, exception: dict[str, Any]) -> dict[str, Any]:
        return self.call("POST", "/v1/errors/capture", {"exception": exception})

    def schedule_health_check(self, cron_expr: str, task: str) -> dict[str, Any]:
        return self.call("POST", "/v1/cron/create", {"cron_expr": cron_expr, "task": task})


@dataclass(frozen=True)
class WorkOrder:
    work_order_id: str
    photo_count: int
    dispatch_status: str
    follow_up_due: bool


def observation_for(order: WorkOrder) -> dict[str, Any]:
    """Choose an observable event from the workflow state."""
    if order.photo_count == 0:
        level = "warning"
        decision = "request_photo"
    elif order.dispatch_status != "assigned":
        level = "error"
        decision = "review_dispatch"
    elif order.follow_up_due:
        level = "info"
        decision = "schedule_follow_up"
    else:
        level = "info"
        decision = "complete"
    return {
        "work_order_id": order.work_order_id,
        "level": level,
        "decision": decision,
        "photo_count": order.photo_count,
        "dispatch_status": order.dispatch_status,
        "follow_up_due": order.follow_up_due,
    }


def send_observation(client: InfraiClient, order: WorkOrder) -> dict[str, Any]:
    observation = observation_for(order)
    return client.capture(observation)


def main() -> None:
    order = WorkOrder("wo-1042", photo_count=2, dispatch_status="assigned", follow_up_due=True)
    observation = observation_for(order)
    print(json.dumps(observation, sort_keys=True))
    if os.environ.get("INFRAI_API_KEY"):
        client = InfraiClient()
        result = send_observation(client, order)
        schedule = client.schedule_health_check("0 * * * *", "https://example.com/health/field-service")
        print(json.dumps({"capture": result, "health_check": schedule}, sort_keys=True))
    else:
        print("Set INFRAI_API_KEY to send the observation and schedule the health check.")


if __name__ == "__main__":
    main()
