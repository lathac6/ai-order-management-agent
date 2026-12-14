import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from unittest.mock import patch, MagicMock
client = TestClient(app)

def test_home():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["message"] == "AI Order Management Agent is running"

def test_get_all_orders():
    response = client.get("/orders/")
    assert response.status_code == 200

def test_get_all_refunds():
    response = client.get("/refunds/")
    assert response.status_code == 200

def test_get_all_escalations():
    response = client.get("/escalations/")
    assert response.status_code == 200

def test_agent_chat_order_status():
    mock_response = MagicMock()
    mock_response.function_calls = None
    mock_response.text = "Order 1 is delivered."

    with patch("app.main.ask_agent", return_value=mock_response), \
         patch("app.main.execute_agent_tool", return_value="Order 1 is delivered."):

        response = client.post(
            "/agent/chat",
            json={"message": "Where is my order 1?"}
        )

    assert response.status_code == 200
    assert response.json()["agent_result"] == "Order 1 is delivered."

def test_agent_escalation():
    with patch(
        "app.main.create_escalation_request",
        return_value={
            "success": True,
            "escalation_id": 100,
            "order_id": 2,
            "issue": "Delivery problem",
            "priority": "high",
            "status": "open"
        }
    ):
        response = client.post(
            "/agent/escalate",
            json={
                "order_id": 2,
                "issue": "Delivery problem",
                "priority": "high"
            }
        )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["priority"] == "high"


def test_agent_refund_confirmation():
    with patch(
        "app.main.create_refund_request",
        return_value={
            "success": True,
            "refund_id": 101,
            "order_id": 2,
            "status": "requested"
        }
    ):
        response = client.post(
            "/agent/refund/confirm",
            json={
                "order_id": 2,
                "reason": "Customer requested refund",
                "confirmed": True
            }
        )

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["order_id"] == 2
