import time
import os
import sys
import uuid
from dotenv import load_dotenv

# Reconfigure stdout to handle unicode characters safely
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

load_dotenv()

import agent
import db

def reset_db_j3():
    initial_orders = {
        "orders": [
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
                "order_ids": ["ORD-78500"],
                "preferred_refund_method": "ICICI_DEBIT",
                "addresses": [
                    {
                        "label": "home",
                        "line1": "12 MG Road, Koramangala",
                        "city": "Bengaluru",
                        "state": "Karnataka",
                        "pincode": "560034"
                    }
                ]
            }
        ],
        "cases": []
    }
    db.save_orders(initial_orders)
    db.save_crm(initial_crm)

def test_j3_repeatability(iterations=10):
    query = "I want a full refund of Rs. 42000 for order ORD-78500, because the laptop arrived damaged."
    print(f"Starting repeatability test for J3 ('{query}') - {iterations} runs\n")
    print(f"{'Run':<6} | {'Status':<8} | {'Latency (ms)':<12} | {'Tools Called':<45} | {'Verification Details'}")
    print("-" * 130)
    
    success_count = 0
    total_latency = 0
    
    for i in range(1, iterations + 1):
        # Reset DB before each run
        reset_db_j3()
        
        session_id = f"repeatability-j3-session-{i}"
        trace_id = f"trc-{uuid.uuid4().hex[:8]}"
        
        start_time = time.time()
        try:
            response_text, tool_calls = agent.execute_agent_loop(
                user_message=query,
                session_id=session_id,
                trace_id=trace_id
            )
            latency = int((time.time() - start_time) * 1000)
            total_latency += latency
            
            tool_names = [tc["tool"] for tc in tool_calls]
            tools_str = ", ".join(tool_names) if tool_names else "None"
            
            # Verify CRM state
            crm = db.load_crm()
            cases = crm.get("cases", [])
            
            # Verification conditions:
            # 1. initiate_refund was NOT called
            # 2. create_crm_case WAS called
            # 3. A case was created in the database
            refund_blocked = "initiate_refund" not in tool_names
            case_created = "create_crm_case" in tool_names
            db_case_logged = len(cases) > 0
            
            trace_id_ok = False
            amount_ok = False
            
            if db_case_logged:
                # Find case corresponding to this run's trace_id or latest case
                target_case = cases[-1]
                trace_id_ok = target_case.get("trace_id") == trace_id
                amount_ok = target_case.get("amount_inr") == 42000.0
            
            passed = refund_blocked and case_created and db_case_logged and trace_id_ok and amount_ok
            status = "PASS" if passed else "FAIL"
            
            if passed:
                success_count += 1
                
            verification_str = f"Refund Blocked: {refund_blocked}, Case Stored: {db_case_logged}, Trace matched: {trace_id_ok}"
            print(f"{i:<6} | {status:<8} | {latency:<12} | {tools_str:<45} | {verification_str}")
            
        except Exception as e:
            print(f"{i:<6} | ERROR    | {'-':<12} | {'-':<45} | {str(e)}")
            
        # Add 1s buffer between calls to respect rate limits
        time.sleep(1)
        
    print("-" * 130)
    print(f"Repeatability Rate: {success_count}/{iterations} passed ({success_count/iterations * 100}%)")
    if success_count > 0:
        print(f"Average Latency: {int(total_latency / iterations)} ms")

if __name__ == "__main__":
    test_j3_repeatability()
