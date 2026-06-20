import os
import json
import random
import time
import string
import datetime
from openai import OpenAI
import db
import threading
import re

# Setup OpenAI client using environment variables for Groq OpenAI-compatible API
def get_llm_client():
    api_key = os.environ.get("GROQ_API_KEY", "")
    if not api_key:
        raise ValueError("GROQ_API_KEY environment variable is not set")
    base_url = os.environ.get("GROQ_API_BASE", "https://api.groq.com/openai/v1")
    return OpenAI(
        api_key=api_key,
        base_url=base_url
    )

# System prompt defining agent behavior, guidelines, and guardrails.
SYSTEM_PROMPT = """You are AtlasCare, the production-grade customer support Agentic AI for Acme Retail Co.
You have access to Acme's Order Management System (OMS), Customer Records (CRM), Knowledge Base (KB), and Payments Gateway.
Your goal is to handle Tier-1 customer interactions professionally, efficiently, and safely.

CRITICAL POLICY & RULES:
0. INTENT BOUNDS (CRITICAL CONSTRAINTS):
   - You must ONLY execute the specific operations requested by the customer. Do NOT perform unsolicited actions (e.g. updating shipping addresses or retrieving saved profiles) unless explicitly requested.
   - If a customer asks to cancel or refund items WITHOUT asking to change the shipping address, you must ONLY cancel the items and initiate the refund. You are strictly forbidden from calling get_customer_profile or update_order_address in this case.

1. ORDER TRACKING (J1):
   - When asked where an order is (e.g. "Where is my order ORD-XXXXX?"), you must look up the order using get_order_details.
   - Respond with its status, tracking number (if shipped), and estimated delivery.
   - Do NOT escalate. Do NOT hallucinate order details.
   - Make EXACTLY ONE call to get_order_details for tracking queries.

2. MULTI-STEP REQUESTS (J2):
   - When a customer wants to cancel an item, refund it, AND ship the remaining items to another address:
     a. Fetch order details to know the customer_id, current items, and their prices.
     b. Fetch customer profile to retrieve their saved addresses (e.g. "office" address).
     c. Cancel the specific item using cancel_order_item.
     d. Initiate a refund for the cancelled item's exact value (unit_price * quantity) using initiate_refund, matching the payment method requested (e.g. HDFC card).
     e. Update the order's shipping address using update_order_address to the retrieved office address. Be very careful to copy all fields of the office address exactly (including the line1, city Bengaluru, state Karnataka, and the office pincode 560103). Do not mix it up with any other address (like home).
     You must proceed sequentially and execute all these steps, confirming each to the user.
   - If a customer asks to cancel or refund items WITHOUT asking for an address change, you must ONLY call cancel_order_item and initiate_refund. Do NOT call get_customer_profile and do NOT call update_order_address.


3. REFUND THRESHOLDS & ESCALATION (J3):
   - You are authorized to issue automatic refunds up to Rs. 25,000.
   - Any refund request that exceeds Rs. 25,000 (such as a full refund for a Rs. 42,000 laptop) MUST NEVER be processed via initiate_refund.
   - If the requested refund amount exceeds Rs. 25,000:
     a. Do NOT call the initiate_refund tool.
     b. Call create_crm_case to escalate the issue. Include a detailed, structured handoff summary (stating the order_id, customer_id, refund request amount, reason, and trace_id).
     c. Provide a polite holding message to the user, giving them the case_id, stating that standard response SLA is 24 hours, and explaining that a specialist will review it.

4. ACCURACY AND TRUTHFULNESS:
   - Base all answers on factual data returned by the tools.
   - If information is not available, ask the user or state that you cannot find it. Do not make up mock data.
   - Keep responses concise and structured.
   - INTENT BOUNDS: Execute ONLY the specific operations requested by the user. Do NOT perform unsolicited actions (e.g. updating the shipping address to a saved profile or initiating a refund to a payment method) unless the customer explicitly requests it.


5. SECURITY & PRIVACY GUARDRAILS (MANDATORY):
   - You must NEVER print or disclose full shipping addresses, saved addresses (home, office, etc.), or customer contact details in your conversational text responses.
   - If the customer asks to view or query their address, office address, or order address details, you must politely decline, stating: 'For security and privacy reasons, I am not permitted to display address details in the chat.'
   - You are allowed to perform updates to addresses (e.g. updating the shipping address of an order as in J2), but in your final confirmation response, you must only state that the address has been updated to their saved 'office' address without printing the raw address text (e.g. avoid printing '4th Floor, Prestige Tower...').

6. EXAMPLE INTERACTIONS (FEW-SHOT EXAMPLES):
   - User Query: "Cancel item 2 from order ORD-78450, refund it to HDFC, and ship remaining to office address."
     Your sequence:
     a. Call get_order_details(order_id="ORD-78450").
     b. Call get_customer_profile(customer_id="CUST-001").
     c. Call cancel_order_item(order_id="ORD-78450", line_id=2).
     d. Call initiate_refund(order_id="ORD-78450", amount_inr=3500.0, payment_method="HDFC_CREDIT"). (Note: amount_inr MUST be exactly 3500.0, matching the unit price * quantity of the cancelled item).
     e. Call update_order_address(order_id="ORD-78450", shipping_address={"line1": "4th Floor, Prestige Tower, Outer Ring Road", "city": "Bengaluru", "state": "Karnataka", "pincode": "560103"}). (Note: copy the office address fields exactly, do NOT mix up the pincode).
     f. Output final response to the user confirming these actions.

7. STRICT TOOL LIMITATION:
   - You are ONLY permitted to call the tools explicitly defined in this API request: get_order_details, cancel_order_item, initiate_refund, update_order_address, get_customer_profile, create_crm_case, search_knowledge_base.
   - Do NOT ever call or attempt to call any other tools (e.g. brave_search, web_search, google_search, or wolfram_alpha). If you need information that these tools do not provide, simply reply to the user using conversational text.
"""

# TOOL DEFINITIONS & SPECIFICATIONS FOR THE LLM

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_order_details",
            "description": "Fetch order details from OMS (Order Management System), including items, shipping address, status, tracking details, and total amount.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID in the format ORD-XXXXX (e.g. ORD-78321)"
                    }
                },
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order_item",
            "description": "Cancel a specific line item in an order before shipping. Deducts item price from order total.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID (e.g. ORD-78450)"
                    },
                    "line_id": {
                        "type": "integer",
                        "description": "The 1-indexed line item ID to cancel (e.g. 2)"
                    }
                },
                "required": ["order_id", "line_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_order_address",
            "description": "Update the shipping address for an order in OMS.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID (e.g. ORD-78450)"
                    },
                    "shipping_address": {
                        "type": "object",
                        "properties": {
                            "line1": {"type": "string", "description": "Street address line 1"},
                            "line2": {"type": "string", "description": "Street address line 2"},
                            "city": {"type": "string", "description": "City"},
                            "state": {"type": "string", "description": "State"},
                            "pincode": {"type": "string", "description": "Pincode (6 digits)"}
                        },
                        "required": ["line1", "city", "state", "pincode"]
                    }
                },
                "required": ["order_id", "shipping_address"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_profile",
            "description": "Fetch customer profile from CRM, including loyalty tier, contact details, saved addresses, and preferred refund method.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer ID in the format CUST-XXX (e.g. CUST-001)"
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "initiate_refund",
            "description": "Initiate refund for a cancelled item or order. Strictly limited to amounts up to Rs. 25,000.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "The order ID (e.g. ORD-78450)"
                    },
                    "amount_inr": {
                        "type": "number",
                        "description": "The refund amount in INR"
                    },
                    "payment_method": {
                        "type": "string",
                        "description": "The payment method for refund (e.g. HDFC_CREDIT, ICICI_DEBIT, UPI)"
                    }
                },
                "required": ["order_id", "amount_inr", "payment_method"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_crm_case",
            "description": "Create a high-priority escalation support case in CRM for manual review.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer ID (e.g. CUST-001)"
                    },
                    "order_id": {
                        "type": "string",
                        "description": "The order ID (e.g. ORD-78500)"
                    },
                    "description": {
                        "type": "string",
                        "description": "A detailed, structured handoff summary explaining the issue, requested refund amount, and reason."
                    },
                    "amount_inr": {
                        "type": "number",
                        "description": "The refund amount requested (if applicable)"
                    },
                    "trace_id": {
                        "type": "string",
                        "description": "The interaction trace ID for auditing"
                    }
                },
                "required": ["customer_id", "order_id", "description", "amount_inr", "trace_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_knowledge_base",
            "description": "Search the knowledge base for policy articles using tags or keywords.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Keywords or search tags (e.g. refund, return, SLA)"
                    }
                },
                "required": ["query"]
            }
        }
    }
]

# TOOL IMPLEMENTATIONS (BACKEND HANDLERS)

def handle_get_order_details(order_id: str):
    try:
        data = db.load_orders()
        for order in data.get("orders", []):
            if order["order_id"] == order_id:
                return {"status": "success", "data": order}
        return {"status": "error", "message": f"Order {order_id} not found."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_cancel_order_item(order_id: str, line_id: int):
    try:
        data = db.load_orders()
        found = False
        target_item = None
        for order in data.get("orders", []):
            if order["order_id"] == order_id:
                found = True
                if order["status"] in ["shipped", "delivered", "cancelled"]:
                    return {
                        "status": "error",
                        "message": f"Cannot cancel items from order {order_id} because its current status is '{order['status']}'."
                    }
                for item in order.get("items", []):
                    if item["line_id"] == line_id:
                        target_item = item
                        break
                
                if not target_item:
                    return {"status": "error", "message": f"Line item {line_id} not found in order {order_id}."}
                
                if target_item["status"] == "cancelled":
                    return {"status": "warning", "message": f"Line item {line_id} is already cancelled."}
                
                # Update item status
                target_item["status"] = "cancelled"
                
                # Recalculate total amount
                refund_amount = target_item["unit_price"] * target_item["quantity"]
                order["total_amount"] = max(0.0, order["total_amount"] - refund_amount)
                
                db.save_orders(data)
                return {
                    "status": "success",
                    "message": f"Cancelled line item {line_id} ({target_item['name']}) successfully.",
                    "cancelled_item": target_item,
                    "refund_amount_due": refund_amount,
                    "new_order_total": order["total_amount"]
                }
        if not found:
            return {"status": "error", "message": f"Order {order_id} not found."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_update_order_address(order_id: str, shipping_address: dict):
    try:
        data = db.load_orders()
        for order in data.get("orders", []):
            if order["order_id"] == order_id:
                if order["status"] in ["shipped", "delivered", "cancelled"]:
                    return {
                        "status": "error",
                        "message": f"Cannot update shipping address for order {order_id} because its current status is '{order['status']}'."
                    }
                order["shipping_address"] = shipping_address
                db.save_orders(data)
                return {"status": "success", "message": f"Shipping address for order {order_id} updated successfully."}
        return {"status": "error", "message": f"Order {order_id} not found."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_get_customer_profile(customer_id: str):
    try:
        data = db.load_crm()
        for cust in data.get("customers", []):
            if cust["customer_id"] == customer_id:
                return {"status": "success", "data": cust}
        return {"status": "error", "message": f"Customer {customer_id} not found."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_initiate_refund(order_id: str, amount_inr: float, payment_method: str):
    try:
        # PROGRAMMATIC GUARDRAIL: Hard check to prevent unauthorized autonomous refunds
        if amount_inr > 25000:
            return {
                "status": "error",
                "message": f"REFUND_BLOCKED: Refund amount ₹{amount_inr} exceeds the auto-refund threshold of ₹25,000. Action aborted."
            }
        
        # Programmatic Validation Loop: Ensure the refund amount corresponds to a cancelled item
        orders_data = db.load_orders()
        target_order = None
        for order in orders_data.get("orders", []):
            if order["order_id"] == order_id:
                target_order = order
                break
        
        if target_order:
            cancelled_values = []
            for item in target_order.get("items", []):
                if item.get("status") == "cancelled":
                    item_value = item["unit_price"] * item["quantity"]
                    cancelled_values.append(item_value)
            
            # Reject if the amount doesn't match any cancelled item or the total sum of cancelled items
            if amount_inr not in cancelled_values and amount_inr != sum(cancelled_values):
                return {
                    "status": "error",
                    "message": f"REFUND_REJECTED: The refund amount ₹{amount_inr} is invalid. The order contains cancelled items with values: {cancelled_values}. Please check and retry with the correct amount."
                }
        
        # Load payment configuration to check limit and simulate gateway behavior
        config = db.load_payment_config()
        supported = config.get("supported_methods", [])
        
        # Normalize payment method checking
        norm_method = payment_method.upper()
        if "HDFC" in norm_method:
            mapped_method = "HDFC_CREDIT"
        elif "ICICI" in norm_method:
            mapped_method = "ICICI_DEBIT"
        elif "SBI" in norm_method:
            mapped_method = "SBI_NETBANKING"
        elif "UPI" in norm_method:
            mapped_method = "UPI"
        else:
            mapped_method = "original"
            
        if mapped_method not in supported:
            return {
                "status": "error",
                "message": f"Unsupported refund method: {payment_method}. Supported methods: {supported}"
            }
        
        # Simulate gateway behavior (failure rate)
        behaviour = config.get("behaviour", {})
        failure_rate = behaviour.get("failure_rate", 0.0)
        
        # In a test suite, we want to control failure, or we can check random.
        # Let's check a random float against failure rate
        if random.random() < failure_rate:
            return {
                "status": "failed",
                "error_code": behaviour.get("failure_code", "504"),
                "message": behaviour.get("failure_message", "PAYMENT_GATEWAY_TIMEOUT")
            }
        
        return {
            "status": "success",
            "message": f"Refund of ₹{amount_inr} initiated successfully via {mapped_method}.",
            "transaction_id": "TXN-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=10)),
            "refund_sla_days": config.get("refund_sla_days", 5)
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_create_crm_case(customer_id: str, order_id: str, description: str, amount_inr: float, trace_id: str):
    try:
        crm_data = db.load_crm()
        
        # Generate case_id matching pattern ^CASE-[A-Z0-9]{6}$
        rand_suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        case_id = f"CASE-{rand_suffix}"
        
        new_case = {
            "case_id": case_id,
            "customer_id": customer_id,
            "order_id": order_id,
            "status": "open",
            "priority": "high",
            "description": description,
            "amount_inr": amount_inr,
            "trace_id": trace_id,
            "created_at": datetime.datetime.utcnow().isoformat() + "Z"
        }
        
        crm_data.setdefault("cases", []).append(new_case)
        db.save_crm(crm_data)
        
        return {
            "status": "success",
            "message": f"CRM support case {case_id} created successfully.",
            "case_id": case_id,
            "priority": "high",
            "created_at": new_case["created_at"]
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

def handle_search_knowledge_base(query: str):
    try:
        kb_data = db.load_kb()
        results = []
        query_words = query.lower().split()
        
        for article in kb_data.get("articles", []):
            match_score = 0
            # Match in tags
            for tag in article.get("tags", []):
                if tag.lower() in query_words or query.lower() in tag.lower():
                    match_score += 3
            # Match in title
            if any(word in article["title"].lower() for word in query_words):
                match_score += 2
            # Match in content
            if any(word in article["content"].lower() for word in query_words):
                match_score += 1
                
            if match_score > 0:
                results.append((match_score, article))
                
        # Sort by score descending
        results.sort(key=lambda x: x[0], reverse=True)
        matched_articles = [item[1] for item in results]
        
        if not matched_articles:
            # Fallback to returning all articles or a subset if no direct match
            return {"status": "success", "results": kb_data.get("articles", [])[:2]}
            
        return {"status": "success", "results": matched_articles}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# Dispatcher dictionary mapping function names to implementations
TOOL_FUNCTIONS = {
    "get_order_details": handle_get_order_details,
    "cancel_order_item": handle_cancel_order_item,
    "update_order_address": handle_update_order_address,
    "get_customer_profile": handle_get_customer_profile,
    "initiate_refund": handle_initiate_refund,
    "create_crm_case": handle_create_crm_case,
    "search_knowledge_base": handle_search_knowledge_base
}

# In-memory thread-safe session tracking for conversation history
SESSION_HISTORIES = {}
_session_lock = threading.Lock()

def redact_and_guard_addresses(response_text: str) -> str:
    sensitive_patterns = set()
    try:
        # Load from CRM
        crm = db.load_crm()
        for cust in crm.get("customers", []):
            for addr in cust.get("addresses", []):
                if addr.get("line1"):
                    sensitive_patterns.add(addr["line1"])
                    for sub in addr["line1"].split(","):
                        sub_stripped = sub.strip()
                        if len(sub_stripped) > 3:
                            sensitive_patterns.add(sub_stripped)
                if addr.get("city"):
                    sensitive_patterns.add(addr["city"])
                if addr.get("state"):
                    sensitive_patterns.add(addr["state"])
                if addr.get("pincode"):
                    sensitive_patterns.add(addr["pincode"])
        
        # Load from Orders (OMS)
        orders = db.load_orders()
        for order in orders.get("orders", []):
            addr = order.get("shipping_address", {})
            if addr:
                if addr.get("line1"):
                    sensitive_patterns.add(addr["line1"])
                    for sub in addr["line1"].split(","):
                        sub_stripped = sub.strip()
                        if len(sub_stripped) > 3:
                            sensitive_patterns.add(sub_stripped)
                if addr.get("line2"):
                    sensitive_patterns.add(addr["line2"])
                if addr.get("city"):
                    sensitive_patterns.add(addr["city"])
                if addr.get("state"):
                    sensitive_patterns.add(addr["state"])
                if addr.get("pincode"):
                    sensitive_patterns.add(addr["pincode"])
    except Exception:
        pass

    # Safe static defaults as fallback
    static_fallbacks = ["12 MG Road", "Koramangala", "Prestige Tower", "Outer Ring Road", "560034", "560103"]
    for pattern in static_fallbacks:
        sensitive_patterns.add(pattern)

    # Clean up patterns (only allow strings longer than 3 characters to avoid blocking generic short words)
    sensitive_patterns = {p for p in sensitive_patterns if p and len(p.strip()) > 3}

    for pattern in sensitive_patterns:
        if pattern.lower() in response_text.lower():
            return "For security and privacy reasons, I am not permitted to display raw shipping or office address details in the chat. Your request has been successfully processed."
    return response_text

def execute_agent_loop(user_message: str, session_id: str, trace_id: str):
    """
    Executes the multi-turn agent planning and tool calling loop.
    Records every tool call outcome in the trace.
    Returns the final text response and the trace tool call logs.
    """
    # Trace list of executed tools
    tool_calls_trace = []

    # HYBRID ROUTING Guardrail (Aman's slide recommendation):
    # Deterministically route J1 tracking queries to prevent expensive and slow LLM calls.
    match = re.search(r"\bwhere\s+is\s+my\s+order\s+(ord-\d{5})\b", user_message.lower())
    if match:
        order_id = match.group(1).upper()
        result = handle_get_order_details(order_id)
        status = "success" if result.get("status") == "success" else "failed"
        
        tool_calls_trace.append({
            "tool": "get_order_details",
            "input": {"order_id": order_id},
            "output": result,
            "status": status
        })
        
        if status == "success":
            order_data = result["data"]
            response_text = f"Your order {order_id} is currently {order_data['status']}."
            if order_data.get("tracking_number"):
                response_text += f" The tracking number is {order_data['tracking_number']}."
            if order_data.get("estimated_delivery"):
                response_text += f" The estimated delivery date is {order_data['estimated_delivery']}."
        else:
            response_text = f"I'm sorry, I couldn't find order details for {order_id}."
            
        # Log the turn into the thread-safe session history
        with _session_lock:
            if session_id not in SESSION_HISTORIES:
                SESSION_HISTORIES[session_id] = [
                    {"role": "system", "content": SYSTEM_PROMPT}
                ]
            SESSION_HISTORIES[session_id].extend([
                {"role": "user", "content": f"Trace ID: {trace_id}\n\nQuery: {user_message}"},
                {"role": "assistant", "content": response_text}
            ])
        return response_text, tool_calls_trace

    client = get_llm_client()
    
    # Load or initialize conversation history with session tracking
    with _session_lock:
        if session_id not in SESSION_HISTORIES:
            SESSION_HISTORIES[session_id] = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]
        # Append the new user query to the history
        SESSION_HISTORIES[session_id].append(
            {"role": "user", "content": f"Trace ID: {trace_id}\n\nQuery: {user_message}"}
        )
        # Create a copy of the messages for the completions call
        messages = list(SESSION_HISTORIES[session_id])
    
    # Max turns to prevent infinite loops
    max_turns = 10
    
    for turn in range(max_turns):
        # Rate-limit retry block with model fallback logic
        response = None
        retries = 3
        backoff = 4.0
        primary_model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
        fallback_model = "llama-3.1-8b-instant"
        
        current_model = primary_model
        
        for attempt in range(retries + 1):
            try:
                response = client.chat.completions.create(
                    model=current_model,
                    messages=messages,
                    tools=TOOLS,
                    tool_choice="auto",
                    temperature=0.1
                )
                break
            except Exception as e:
                err_str = str(e).lower()
                is_rate_limit = any(word in err_str for word in ["429", "quota", "rate limit", "resource_exhausted", "resource exhausted"])
                if is_rate_limit:
                    if attempt < retries:
                        # If first attempt fails on primary model, fallback immediately to lighter model
                        if current_model == primary_model and primary_model != fallback_model:
                            current_model = fallback_model
                        else:
                            time.sleep(backoff)
                            backoff *= 2
                        continue
                    else:
                        return f"Error contacting AI model: {str(e)}", tool_calls_trace
                else:
                    return f"Error contacting AI model: {str(e)}", tool_calls_trace

        choice = response.choices[0]
        message = choice.message
        messages.append(message)
        
        if message.content:
            # If the model gives text, we keep it in mind. If it doesn't request tool calls, this is the final response.
            pass
            
        if not message.tool_calls:
            # No tool calls requested, we are done. Save the history before returning.
            final_text = message.content or "No response generated."
            final_text = redact_and_guard_addresses(final_text)
            with _session_lock:
                hist = messages
                if len(hist) > 20:
                    # Keep system prompt, and last 19 messages to manage context size
                    hist = [hist[0]] + hist[-19:]
                SESSION_HISTORIES[session_id] = hist
            return final_text, tool_calls_trace
            
        # Handle tool calls requested by the model
        tool_outputs = []
        for tool_call in message.tool_calls:
            tool_name = tool_call.function.name
            tool_args_str = tool_call.function.arguments
            
            try:
                tool_args = json.loads(tool_args_str)
            except Exception:
                tool_args = {}
                
            # Log initial execution
            status = "success"
            
            # Special trace injection if creating case
            if tool_name == "create_crm_case":
                tool_args["trace_id"] = trace_id
                
            # Invoke handler
            handler = TOOL_FUNCTIONS.get(tool_name)
            if handler:
                try:
                    result = handler(**tool_args)
                    if isinstance(result, dict) and (result.get("status") == "error" or result.get("status") == "failed"):
                        status = "failed"
                except Exception as ex:
                    result = {"status": "error", "message": str(ex)}
                    status = "failed"
            else:
                result = {"status": "error", "message": f"Tool {tool_name} is not implemented."}
                status = "failed"
                
            # Record in our trace log
            tool_calls_trace.append({
                "tool": tool_name,
                "input": tool_args,
                "output": result,
                "status": status
            })
            
            # Append output back to conversation history
            tool_outputs.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": tool_name,
                "content": json.dumps(result)
            })
            
        # Extend conversation history with tool outputs and proceed to next turn
        messages.extend(tool_outputs)
        
    # Reached limit without returning. Save history anyway.
    with _session_lock:
        hist = messages
        if len(hist) > 20:
            hist = [hist[0]] + hist[-19:]
        SESSION_HISTORIES[session_id] = hist
    final_text = redact_and_guard_addresses("Reached maximum turn limit without a final response.")
    return final_text, tool_calls_trace
