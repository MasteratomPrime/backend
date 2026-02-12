import random
import uuid
from copy import deepcopy

from locust import HttpUser, between, task


WEBHOOK_FRAMES = [
    {
        "idempotency_key": "evt-001",
        "event_type": "order.created",
        "payload": {
            "order_id": "ORD-2024-1234",
            "customer": "Jan Kowalski",
            "amount": 299.99,
            "currency": "PLN",
        },
    },
    {
        "idempotency_key": "evt-002",
        "event_type": "order.paid",
        "payload": {
            "order_id": "ORD-2024-1234",
            "payment_method": "card",
            "paid_at": "2024-12-01T14:30:00Z",
        },
    },
    {
        "idempotency_key": "evt-003",
        "event_type": "order.shipped",
        "payload": {
            "order_id": "ORD-2024-1234",
            "tracking_number": "PL1234567890",
            "carrier": "DPD",
        },
    },
    {
        "idempotency_key": "evt-004",
        "event_type": "user.registered",
        "payload": {"user_id": "USR-9876", "email": "jan@example.com"},
    },
    {
        "idempotency_key": "evt-005",
        "event_type": "payment.failed",
        "payload": {"order_id": "ORD-2024-5678", "reason": "insufficient_funds"},
    },
]

UNIQUE_IDEMPOTENCY_KEY_RATE = 0.9


def build_webhook_frame() -> dict:
    frame = deepcopy(random.choice(WEBHOOK_FRAMES))
    if random.random() < UNIQUE_IDEMPOTENCY_KEY_RATE:
        frame["idempotency_key"] = f'{frame["idempotency_key"]}-{uuid.uuid4()}'
    return frame


class WebhookPerfUser(HttpUser):
    """
    Locust perf test:
    - POST /webhook z losową ramką
    - GET /status (lżejsza waga)
    """

    # Najprostsze sensowne oddechy między requestami (konfigurowalne w Locust UI).
    wait_time = between(0.05, 0.3)

    @task(10)
    def post_webhook(self) -> None:
        frame = build_webhook_frame()
        self.client.post(
            "/webhook",
            json=frame,
            headers={"Content-Type": "application/json"},
            name="/webhook",
            timeout=10,
        )

    @task(1)
    def get_status(self) -> None:
        self.client.get("/status", name="/status", timeout=10)
