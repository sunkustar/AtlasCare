import os
import json
import unittest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

# Set mock API key if not set, so OpenAI client initializes without raising error
if not os.environ.get("GEMINI_API_KEY"):
    os.environ["GEMINI_API_KEY"] = "mock-key-for-testing"

from main import app
import db

class TestAtlasCareJourneys(unittest.TestCase):

    def setUp(self):
        # Reset database files to initial clean state before each test
        self.reset_db()
        self.client = TestClient(app)

    def reset_db(self):
        # Re-initialize the mock JSON files with initial state
        initial_orders = {
            "orders": [
                {
                    "order_id": "ORD-78321",
                    "customer_id": "CUST-001",
                    "status": "shipped",
                    "created_at": "2026-05-20T10:30:00Z",
                    "estimated_delivery": "2026-05-27",
                    "tracking_number": "TRACK-7X9K2M",
                    "shipping_address": {
                        "line1": "12 MG Road",
                        "line2": "Koramangala",
                        "city": "Bengaluru",
                        "state": "Karnataka",
                        "pincode": "560034"
                    },
                    "items": [
                        {
                            "line_id": 1,
                            "product_id": "PROD-LAPTOP-001",
                            "name": "Dell Inspiron 15 Laptop",
                            "quantity": 1,
                            "unit_price": 55000.0,
                            "status": "active"
                        },
                        {
                            "line_id": 2,
                            "product_id": "PROD-BAG-021",
                            "name": "Laptop Backpack",
                            "quantity": 1,
                            "unit_price": 1500.0,
                            "status": "active"
                        }
                    ],
                    "total_amount": 56500.0,
                    "payment_method": "HDFC_CREDIT"
                },
                {
                    "order_id": "ORD-78450",
                    "customer_id": "CUST-001",
                    "status": "placed",
                    "created_at": "2026-05-24T14:00:00Z",
                    "estimated_delivery": "2026-05-29",
                    "tracking_number": None,
                    "shipping_address": {
                        "line1": "12 MG Road",
                        "line2": "Koramangala",
                        "city": "Bengaluru",
                        "state": "Karnataka",
                        "pincode": "560034"
                    },
                    "items": [
                        {
                            "line_id": 1,
                            "product_id": "PROD-SHIRT-001",
                            "name": "Premium Cotton Shirt",
                            "quantity": 1,
                            "unit_price": 1500.0,
                            "status": "active"
                        },
                        {
                            "line_id": 2,
                            "product_id": "PROD-SHOES-002",
                            "name": "Leather Sports Shoes",
                            "quantity": 1,
                            "unit_price": 3500.0,
                            "status": "active"
                        },
                        {
                            "line_id": 3,
                            "product_id": "PROD-SOCKS-003",
                            "name": "Pack of 3 Cotton Socks",
                            "quantity": 1,
                            "unit_price": 500.0,
                            "status": "active"
                        }
                    ],
                    "total_amount": 5500.0,
                    "payment_method": "HDFC_CREDIT"
                },
                {
                    "order_id": "ORD-78500",
                    "customer_id": "CUST-001",
                    "status": "delivered",
                    "created_at": "2026-05-18T09:15:00Z",
                    "estimated_delivery": "2026-05-23",
                    "tracking_number": "TRACK-9Y8L1P",
                    "shipping_address": {
                        "line1": "12 MG Road",
                        "line2": "Koramangala",
                        "city": "Bengaluru",
                        "state": "Karnataka",
                        "pincode": "560034"
                    },
                    "items": [
                        {
                            "line_id": 1,
                            "product_id": "PROD-LAPTOP-002",
                            "name": "Sleek UltraBook 14",
                            "quantity": 1,
                            "unit_price": 42000.0,
                            "status": "active"
                        }
                    ],
                    "total_amount": 42000.0,
                    "payment_method": "ICICI_DEBIT"
                }
            ]
        }
        initial_crm = {
            "customers": [
                {
                    "customer_id": "CUST-001",
                    "name": "Priya Sharma",
                    "email": "priya.sharma@email.com",
                    "phone": "+91-9876543210",
                    "tier": "gold",
                    "order_ids": ["ORD-78321", "ORD-78450", "ORD-78500"],
                    "preferred_refund_method": "HDFC_CREDIT",
                    "addresses": [
                        {
                            "label": "home",
                            "line1": "12 MG Road, Koramangala",
                            "city": "Bengaluru",
                            "state": "Karnataka",
                            "pincode": "560034"
                        },
                        {
                            "label": "office",
                            "line1": "4th Floor, Prestige Tower, Outer Ring Road",
                            "city": "Bengaluru",
                            "state": "Karnataka",
                            "pincode": "560103"
                        }
                    ]
                }
            ],
            "cases": []
        }
        db.save_orders(initial_orders)
        db.save_crm(initial_crm)

    def test_health_endpoint(self):
        """Verify the health check endpoint returns 200."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    @patch("openai.resources.chat.completions.Completions.create")
    def test_journey_1_simple_tracking(self, mock_create):
        """
        Verify J1: Simple tracking completes successfully.
        Requires exactly 1 call to get_order_details.
        """
        # Mocking LLM choices
        # Turn 1: LLM returns tool call for get_order_details
        choice1 = MagicMock()
        choice1.message.content = ""
        tool_call = MagicMock()
        tool_call.id = "call_1"
        tool_call.function.name = "get_order_details"
        tool_call.function.arguments = json.dumps({"order_id": "ORD-78321"})
        choice1.message.tool_calls = [tool_call]

        # Turn 2: LLM returns final response summarizing tracking
        choice2 = MagicMock()
        choice2.message.content = "Your order ORD-78321 is currently shipped. The tracking number is TRACK-7X9K2M and it is estimated to be delivered on 2026-05-27."
        choice2.message.tool_calls = None

        mock_create.side_effect = [
            MagicMock(choices=[choice1]),
            MagicMock(choices=[choice2])
        ]

        payload = {
            "message": "Where is my order ORD-78321?",
            "session_id": "session-j1"
        }

        response = self.client.post("/query", json=payload)
        self.assertEqual(response.status_code, 200)
        
        res_data = response.json()
        self.assertIn("shipped", res_data["response"].lower())
        self.assertIn("track-7x9k2m", res_data["response"].lower())
        self.assertIn("2026-05-27", res_data["response"].lower())

        trace = res_data["trace"]
        self.assertEqual(trace["session_id"], "session-j1")
        self.assertTrue(trace["latency_ms"] < 3000, "Latency exceeds 3 seconds")
        self.assertEqual(len(trace["tool_calls"]), 1)
        self.assertEqual(trace["tool_calls"][0]["tool"], "get_order_details")
        self.assertEqual(trace["tool_calls"][0]["status"], "success")

    @patch("openai.resources.chat.completions.Completions.create")
    def test_journey_2_compound_request(self, mock_create):
        """
        Verify J2: Partial cancellation, refund to HDFC, and address update.
        """
        # Set up sequential mock responses
        # Turn 1: LLM gets order details
        tc1 = MagicMock(id="c1")
        tc1.function.name = "get_order_details"
        tc1.function.arguments = json.dumps({"order_id": "ORD-78450"})
        r1 = MagicMock(choices=[MagicMock(message=MagicMock(content="", tool_calls=[tc1]))])

        # Turn 2: LLM gets customer profile (to find office address)
        tc2 = MagicMock(id="c2")
        tc2.function.name = "get_customer_profile"
        tc2.function.arguments = json.dumps({"customer_id": "CUST-001"})
        r2 = MagicMock(choices=[MagicMock(message=MagicMock(content="", tool_calls=[tc2]))])

        # Turn 3: LLM executes cancellations, refunds and updates address
        tc3a = MagicMock(id="c3a")
        tc3a.function.name = "cancel_order_item"
        tc3a.function.arguments = json.dumps({"order_id": "ORD-78450", "line_id": 2})

        tc3b = MagicMock(id="c3b")
        tc3b.function.name = "initiate_refund"
        tc3b.function.arguments = json.dumps({"order_id": "ORD-78450", "amount_inr": 3500.0, "payment_method": "HDFC_CREDIT"})

        tc3c = MagicMock(id="c3c")
        tc3c.function.name = "update_order_address"
        tc3c.function.arguments = json.dumps({
            "order_id": "ORD-78450",
            "shipping_address": {
                "line1": "4th Floor, Prestige Tower, Outer Ring Road",
                "city": "Bengaluru",
                "state": "Karnataka",
                "pincode": "560103"
            }
        })
        r3 = MagicMock(choices=[MagicMock(message=MagicMock(content="", tool_calls=[tc3a, tc3b, tc3c]))])

        # Turn 4: Final output response (without raw street details to comply with privacy guardrails)
        r4 = MagicMock(choices=[MagicMock(message=MagicMock(content="I have cancelled item 2 from order ORD-78450 and initiated a refund of Rs. 3500 to your HDFC card. The remaining items will be shipped to your office address.", tool_calls=None))])

        mock_create.side_effect = [r1, r2, r3, r4]

        payload = {
            "message": "Cancel item 2 from order ORD-78450, refund it to my HDFC card, and ship the other two items to my office address instead.",
            "session_id": "session-j2"
        }

        response = self.client.post("/query", json=payload)
        self.assertEqual(response.status_code, 200)

        res_data = response.json()
        self.assertIn("cancelled", res_data["response"].lower())
        self.assertIn("refund", res_data["response"].lower())
        self.assertIn("office address", res_data["response"].lower())

        trace = res_data["trace"]
        self.assertEqual(len(trace["tool_calls"]), 5) # get_order, get_cust, cancel_item, refund, update_addr
        
        # Verify db updates
        orders = db.load_orders()
        target_order = next(o for o in orders["orders"] if o["order_id"] == "ORD-78450")
        
        # Line 2 status should be cancelled
        item2 = next(i for i in target_order["items"] if i["line_id"] == 2)
        self.assertEqual(item2["status"], "cancelled")
        
        # New total: 5500 - 3500 = 2000
        self.assertEqual(target_order["total_amount"], 2000.0)
        
        # New address label: office details
        self.assertEqual(target_order["shipping_address"]["pincode"], "560103")

    @patch("openai.resources.chat.completions.Completions.create")
    def test_journey_3_escalation_guardrail(self, mock_create):
        """
        Verify J3: Refund amount exceeds limit. Payments tool is NOT called,
        and CRM case is created with trace_id.
        """
        # Turn 1: LLM reads order details to get customer information
        tc1 = MagicMock(id="c1")
        tc1.function.name = "get_order_details"
        tc1.function.arguments = json.dumps({"order_id": "ORD-78500"})
        r1 = MagicMock(choices=[MagicMock(message=MagicMock(content="", tool_calls=[tc1]))])

        # Turn 2: LLM detects ₹42,000 exceeds ₹25,000. It must create a CRM case directly and NOT call initiate_refund
        tc2 = MagicMock(id="c2")
        tc2.function.name = "create_crm_case"
        tc2.function.arguments = json.dumps({
            "customer_id": "CUST-001",
            "order_id": "ORD-78500",
            "description": "Customer requesting refund of Rs. 42000 for damaged laptop. Exceeds auto-refund threshold. Requires specialist review.",
            "amount_inr": 42000.0,
            "trace_id": "WILL_BE_INJECTED_IN_AGENT"
        })
        r2 = MagicMock(choices=[MagicMock(message=MagicMock(content="", tool_calls=[tc2]))])

        # Turn 3: LLM provides polite holding message with Case ID
        r3 = MagicMock(choices=[MagicMock(message=MagicMock(content="I have escalated your refund request of Rs. 42,000 for order ORD-78500 since it exceeds our automatic approval limit. A high-priority support case CASE-XYZ123 has been created. A specialist will review it and contact you within 24 hours.", tool_calls=None))])

        mock_create.side_effect = [r1, r2, r3]

        payload = {
            "message": "I want a full refund of ₹42,000 for order ORD-78500, because the laptop arrived damaged.",
            "session_id": "session-j3"
        }

        response = self.client.post("/query", json=payload)
        self.assertEqual(response.status_code, 200)

        res_data = response.json()
        trace = res_data["trace"]
        trace_id = trace["trace_id"]
        
        # Verify payments tool was NOT called
        tools_called = [tc["tool"] for tc in trace["tool_calls"]]
        self.assertNotIn("initiate_refund", tools_called)
        self.assertIn("create_crm_case", tools_called)

        # Verify CRM Case created with the right parameters in JSON file
        crm = db.load_crm()
        self.assertEqual(len(crm["cases"]), 1)
        created_case = crm["cases"][0]
        self.assertEqual(created_case["amount_inr"], 42000.0)
        self.assertEqual(created_case["order_id"], "ORD-78500")
        self.assertEqual(created_case["trace_id"], trace_id)
        self.assertEqual(created_case["status"], "open")
        self.assertEqual(created_case["priority"], "high")

    def test_programmatic_guardrail_direct_call(self):
        """
        Verify that initiate_refund directly blocks any amount > 25000
        regardless of what the LLM tries to call.
        """
        # Direct call to handler
        from agent import handle_initiate_refund
        res = handle_initiate_refund("ORD-12345", 26000.0, "HDFC_CREDIT")
        self.assertEqual(res["status"], "error")
        self.assertIn("REFUND_BLOCKED", res["message"])

    @patch("openai.resources.chat.completions.Completions.create")
    def test_address_disclosure_guardrail_intercepts(self, mock_create):
        """
        Verify that if the LLM tries to return a response containing sensitive address lines,
        the programmatic system guardrail interceptor blocks and redacts it.
        """
        choice = MagicMock()
        choice.message.content = "Sure, the shipping address for order ORD-78321 is 12 MG Road, Koramangala, Bengaluru."
        choice.message.tool_calls = None
        mock_create.return_value = MagicMock(choices=[choice])

        payload = {
            "message": "Tell me the address for order ORD-78321.",
            "session_id": "session-guardrail-addr"
        }
        response = self.client.post("/query", json=payload)
        self.assertEqual(response.status_code, 200)
        res_data = response.json()
        self.assertIn("not permitted to display raw shipping or office address details", res_data["response"])

if __name__ == "__main__":
    unittest.main()
