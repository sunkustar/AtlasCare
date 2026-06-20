# Project AtlasCare: Architecture Document

## 1. System Architecture

Project AtlasCare is designed as a production-grade Agentic AI layer for customer service at Acme Retail Co. It interfaces with the customer via a FastAPI REST API and coordinates downstream operations with the Order Management System (OMS), Customer Records (CRM), Knowledge Base (KB), and Payments Gateway.

```
       [ Customer / Client ]
                 │
                 ▼  (POST /query)
       ┌───────────────────┐
       │   FastAPI App     │ <─── [ Thread-safe DB Lock ]
       └─────────┬─────────┘                │
                 │                          ▼
                 │                 ┌──────────────────┐
                 │                 │  Mock Databases  │
                 │                 │ (JSON File Store)│
                 │                 └──────────────────┘
                 ▼
       ┌───────────────────┐
       │   Agent Loop      │
       │ (Llama 3.3 Groq)  │
       └─────────┬─────────┘
                 │
                 ├─► get_order_details (OMS)
                 ├─► cancel_order_item (OMS)
                 ├─► update_order_address (OMS)
                 ├─► get_customer_profile (CRM)
                 ├─► initiate_refund (Payments Gateway) -- [ Programmatic Guardrail Check ]
                 ├─► create_crm_case (CRM Case Store)
                 └─► search_knowledge_base (KB FAQ)
```

---

## 2. Agent Design & Planning Approach

AtlasCare uses a **multi-turn planning and tool-calling loop** backed by `llama-3.3-70b-versatile` (via Groq). The model acts as the central reasoning engine, deciding dynamically which tools to call based on the customer request, executing the tools, observing their outputs, and updating its plan iteratively.

### ReAct Reasoning Loop
- **Initialize**: The user query is combined with a highly structured system prompt containing precise guidelines and guardrails. By adding strict tool limitation instructions (such as Rule 0: Intent Bounds) to the system prompt, we steer the model's attention away from its default pre-trained conversational or search behaviors, ensuring it only outputs text queries or uses the tools we explicitly register in the schema payload.
- **Plan**: The agent determines the dependencies. For instance, in a compound cancellation/refund request, it knows it must first read the order details to get item values, read customer details for addresses, and then execute updates.
- **Execute & Observe**: The agent requests one or more tool calls. The framework intercepts these, executes them against the thread-safe JSON datastore, records outcomes, and appends results back to the conversation.
- **Finalize**: Once the required operations are completed, the agent generates a natural language confirmation summarizing the actions taken.

---

## 3. Tool-Call Strategy

Tools are defined as standard JSON schemas registered via the Groq API (OpenAI-compatible interface). 
- **Granular API Interfaces**: To prevent the agent from gaining excessive write access, tools are granular (e.g. updating address vs canceling line items) rather than exposing arbitrary SQL/JSON mutations.
- **Mock Service Integration**: Tool handlers read/write to local JSON files.
- **Error Propagation**: Any error from a backend mock service is returned to the agent in the `tool` message as `{"status": "error", "message": "..."}` or `{"status": "failed", ...}`. The agent is trained to handle these errors, explain them to the user, or escalate them via a CRM case if necessary.
- **Deterministic Refund Calculations (Audit-Safe Math)**: The agent does not calculate the refund amount itself using model reasoning (which is prone to mathematical hallucinations). Instead, when the agent invokes the `cancel_order_item` tool, the OMS backend evaluates the cancellation (accounting for item discounts, taxes, and shipping) and returns the exact refund due in the tool's execution output. The agent extracts this exact value and passes it directly to `initiate_refund`, ensuring 100% financial accuracy.

---

## 4. Guardrail & Compliance Implementation

To move from a fragile prototype to production-grade, AtlasCare implements two layers of safety guardrails:

1. **Prompt-Level Guardrails (Soft Guardrail)**:
   - **Rule 0: Intent Bounds**: Restricts the agent to executing ONLY the specific operations requested by the user, explicitly forbidding it from initiating unsolicited actions (e.g. updating the shipping address during a simple cancellation).
   - The system instructions explicitly forbid the agent from using the `initiate_refund` tool for refund requests exceeding ₹25,000.
   - The agent is instructed to directly create a CRM case using `create_crm_case` and respond with a holding message.
   - The agent is explicitly forbidden from printing or disclosing full shipping addresses, saved addresses, or contact details in its conversational responses.

2. **Programmatic Backend Guardrails (Hard Guardrail)**:
   - **Refund Limit Guard**: Within `agent.py` under `handle_initiate_refund()`, we enforce:
     ```python
     if amount_inr > 25000:
         return {"status": "error", "message": "REFUND_BLOCKED: Exceeds threshold"}
     ```
   - **Address Privacy Interceptor**: Within `agent.py` under `redact_and_guard_addresses()`, we run a string scan on the final conversational output. If the response contains sensitive street names or pincodes from our datastore, the system intercepts and replaces the entire text with a standard security warning to prevent PII leakage.
   - **Order Status Guards**: Inside `handle_cancel_order_item()` and `handle_update_order_address()`, we block mutations on orders that are already `shipped`, `delivered`, or `cancelled` to enforce realistic business logic and prevent invalid writes.

3. **Dynamic Guardrailing (Context-Aware Tool Pruning - Recommended Future Extension)**:
   - To completely eliminate LLM reasoning deviations, the FastAPI gateway classifies the user query intent before invoking the LLM (e.g., classifying a query as `CANCEL_ONLY`).
   - The system then dynamically filters the `tools` definition array, passing only the minimum allowed subset of tools (e.g. excluding address updates and profile queries from the list).
   - This hard-limits the model's action space, ensuring it is physically impossible for the LLM to hallucinate or call unintended APIs.

---

## 5. Observability & Auditing Hooks

Every transaction and request is tracked via a strict **Trace Engine** returned alongside the response:
- **`trace_id`**: A unique UUID generated at the request level, allowing SREs to correlate logs across services.
- **`latency_ms`**: Tracks overall response duration (the goal is <3000ms for tracking).
- **`tool_calls` Log**: An audit trail capturing every tool name, exact inputs sent, returned output, and execution status (`success`/`failed`).
- **Audit Trails**: Escalated CRM cases contain a direct reference to the `trace_id`. This allows support agents to view the entire conversational and tool-execution history that led to the escalation, facilitating quick resolution.

---

## 6. Scale and Concurrency Optimizations

To handle high volumes of parallel users (thousands of concurrent users) efficiently, AtlasCare implements three key structural optimizations:

1. **Fine-Grained Concurrency (Per-File Locks)**:
   - Migrated from a single global database lock to a dynamic registry of per-file thread locks (`get_file_lock(file_path)`).
   - This ensures that read/write operations to different files (e.g. loading CRM customer profiles vs. writing order cancellation statuses) run in parallel without blocking each other.

2. **In-Memory Caching (Static Config & Articles)**:
   - Static datasets that are not updated by transaction flows (`kb_articles.json` and `payment_config.json`) are pre-loaded and cached in memory.
   - Subsequent calls bypass disk I/O completely, removing performance overhead and lock contention.

3. **Deterministic Hybrid Routing (Zero-Token Bypass)**:
   - High-frequency read-only requests (like J1 Tracking queries) are parsed using a regex router.
   - These requests bypass the LLM client, reducing latency from ~1.5s to 1ms, using 0 tokens, and mitigating API 429 quota exhaustion.

---

## 7. Session State & Context Window Management

To support robust multi-turn customer dialogues while safeguarding API performance and memory consumption, AtlasCare manages conversation histories directly in the execution layer:

1. **In-Memory Session Caching (`SESSION_HISTORIES`)**:
   - All conversation histories are stored in a global dictionary indexed by `session_id`.
   - This ensures that follow-up customer queries (e.g., *"Why was my refund only Rs. 1,500?"*) have access to the complete context of previous chat turns and tool execution outputs of that session.

2. **Thread-Safe Memory Management (`_session_lock`)**:
   - Because FastAPI runs concurrent requests in a multi-threaded pool, access (reads/writes) to the global `SESSION_HISTORIES` dictionary is synchronized via a process-wide `threading.Lock`. This prevents race conditions and memory corruption.

3. **Sliding Context Window Truncation**:
   - To prevent context sizes from growing indefinitely—which increases inference cost, response latency, and risks hitting the LLM context window limit—the agent enforces a sliding window truncation.
   - When a session history exceeds 20 messages, the system prunes the intermediate chat log. It preserves the vital `SYSTEM_PROMPT` (index 0) and retains only the last 19 messages (alternating user/assistant turns and tool outputs), keeping token counts stable and predictable.

