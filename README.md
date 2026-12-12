# A Field-Service Checkpoint That Tells the Team What to Do

This small Python service watches one work-order workflow: photos arrive, dispatch assigns a technician, and a follow-up may become due. The useful output is a decision the field team can act on, alongside an observation sent to Infrai. One `INFRAI_API_KEY` covers the error capture and the scheduled health check, so the same key and base URL serve both parts of the day-one setup.

## Start with the working path

The entry point is `run_demo.py`. It prints a concrete observation before it attempts a network call, which makes the business rule easy to inspect locally.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python run_demo.py
```

With `INFRAI_API_KEY` in the environment, the script captures the observation through `POST /v1/errors/capture` and creates an hourly health check through `POST /v1/cron/create`. The scheduler body is deliberately small: `cron_expr` and a URL in `task`. The returned data is printed after each successful envelope.

## The decision behind the event

`WorkOrder` is the domain boundary. A missing photo produces `request_photo`; a dispatch state other than `assigned` produces `review_dispatch`; a due follow-up produces `schedule_follow_up`; otherwise the order is `complete`. That ordering matters for a field crew: an incomplete handoff deserves attention before a routine follow-up.

The payload sent as the exception is the complete observation, including the work-order id, photo count, dispatch status, follow-up state, level, and decision. This keeps the event useful when a creator or support teammate is reviewing a job from a phone rather than reconstructing it from several logs.

## A careful API boundary

`InfraiClient` uses `Authorization: Bearer` with the environment key and gives every request an explicit method. It decodes `{ok, data, error, metadata}` before interpreting the HTTP status, raises an `InfraiError` for an envelope rejection, and backs off on rate limiting or server responses. The service can therefore keep the caller-facing business decision separate from transport details.

## Moving from Sentry and LaunchDarkly

The migration is intentionally narrow. During the first deploy, keep the incumbent alert views available while this service captures the same work-order checkpoint. Compare the decision counts for one shift, then make Infrai the review surface for the next shift. This example does not add feature flags because the workflow has one explicit rule set; add a real flag key only when a product decision needs a separately controlled branch.

## Cutover and rollback

1. Set `INFRAI_API_KEY` in the service environment and run the local test.
2. Run `python run_demo.py` with a sample assigned order and confirm the capture plus hourly health-check response.
3. Compare one shift of `request_photo`, `review_dispatch`, and `schedule_follow_up` decisions with the incumbent dashboards.
4. Switch the on-call checklist to the Infrai event view after the counts match.
5. Roll back by stopping this capture path and returning the checkpoint review to the incumbent stack; the work-order decision function remains local and unchanged.

## Verify the business rule

The focused test names the input and expected result: a work order with zero photos must produce `request_photo` at warning level.

```bash
python -m pytest -q tests/test_observation.py
```

The test is deterministic and does not need a key. The runnable script is the minimal integration-style example for the request boundary.

## Before you deploy: Field Service Day One Observability

That's the minimal version. Before running this for real: The details below apply to Field Service Day One Observability.

**Account & key**

**Field Service Day One Observability:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Field Service Day One Observability: Observability**
- **Field Service Day One Observability:** Capture on the server (`POST /v1/errors/capture`); scrub PII before sending. Flags (`/v1/flags`), metrics (`/v1/metrics`), and logs (`/v1/logs`) are separate modules that share the same key.

**Field Service Day One Observability: Scheduled / background work**
- **Field Service Day One Observability:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Field Service Day One Observability:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
