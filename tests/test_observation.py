from src.field_service_observability import WorkOrder, observation_for


def test_missing_work_order_photo_requests_capture_follow_up():
    order = WorkOrder("wo-photo", photo_count=0, dispatch_status="assigned", follow_up_due=False)

    assert observation_for(order) == {
        "work_order_id": "wo-photo",
        "level": "warning",
        "decision": "request_photo",
        "photo_count": 0,
        "dispatch_status": "assigned",
        "follow_up_due": False,
    }
