# Project AtlasCare: Agentic AI for Customer Contact

AtlasCare is an Agentic AI layer designed to autonomously handle Tier-1 customer interactions for Acme Retail Co., integrating with OMS, CRM, Payments, and Knowledge Base systems.

---

## 1. System Requirements & Setup

### Prerequisites
- **Python**: Version 3.10, 3.11, or 3.12 (No other versions are supported).
- **Groq API Key**: An active API Key from Groq console (Llama 3.3 70B model).
- **Gemini API Key**: (Optional fallback) An active Gemini API Key.

### Installation & Environment Setup
1. Unzip the submission archive `CAND-XXXX.zip`.
2. Navigate to the root directory and create a virtual environment:
   ```bash
   python -m venv .venv
   ```
3. Activate the virtual environment:
   - **Windows (Command Prompt)**:
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **Windows (PowerShell)**:
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **macOS/Linux**:
     ```bash
     source .venv/bin/activate
     ```
4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

5. Set up environment variables:
   Create a `.env` file at the project root or export it to your environment:
   ```env
   GROQ_API_KEY=your-groq-api-key-here
   GROQ_API_BASE=https://api.groq.com/openai/v1
   GROQ_MODEL=llama-3.3-70b-versatile
   GEMINI_API_KEY=your-gemini-api-key-here
   ```

---

## 2. Running the Application

Start the FastAPI server locally:
```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```
The server will start at `http://localhost:8000`.

### API Endpoints
- **GET `/health`**: Checks service availability. Returns HTTP 200 with `{"status": "ok"}`.
- **POST `/query`**: The conversational agent interface.
  - **Request Body**:
    ```json
    {
      "message": "Where is my order ORD-78321?",
      "session_id": "session-123"
    }
    ```
  - **Response Body**:
    ```json
    {
      "response": "Order ORD-78321 is currently shipped...",
      "trace": {
        "trace_id": "trc-a1b2c3d4",
        "session_id": "session-123",
        "latency_ms": 1420,
        "tool_calls": [
          {
            "tool": "get_order_details",
            "input": { "order_id": "ORD-78321" },
            "output": { "status": "success", "data": { ... } },
            "status": "success"
          }
        ]
      }
    }
    ```

---

## 3. Testing the Journeys

Two automated integration test scripts are provided in the repository to run and verify all three target journeys.

### Option A: Run Offline Integration Tests (Mocked LLM)
This test suite uses a mocked completions client, allowing you to test the API routes, database locking, trace outputs, and compliance limits fully offline and deterministic.
Execute:
```bash
python test_journeys.py
```

### Option B: Run Live Integration Tests (Real LLM Calls)
This test suite makes actual HTTP requests to your FastAPI application, which in turn calls the real Groq/Gemini API. It features built-in exponential backoff to handle rate limits dynamically.
Execute:
```bash
python test_journeys_live.py
```
Both suites assert:
- **J1 (Tracking)**: Returns correct tracking details, using exactly 1 OMS tool call.
- **J2 (Compound)**: Executes cancellation, payment refund, and shipping address updates sequentially. Verifies mock database updates.
- **J3 (Escalation)**: Blocks auto-refunds above ₹25,000, generates a CRM case linked to the trace ID, and returns a holding message.

### Option C: Live Interactive Console Demo
You can talk to the agent interactively in your shell:
```bash
python run_live_demo.py
```

---

## 4. Repository Structure

```
CAND-XXXX/
├── main.py                 # FastAPI Application entrypoint
├── agent.py                # ReAct planning loop and tool bindings
├── db.py                   # Thread-safe JSON Database interface
├── requirements.txt        # Package dependencies
├── test_journeys.py        # Offline integration test suite (Mocked LLM)
├── test_journeys_live.py   # Live integration test suite (Real Groq/Gemini API)
├── run_live_demo.py        # Interactive CLI tool for testing
├── data/                   # Local JSON Datastore (all test data placed here)
│   ├── orders.json
│   ├── crm_cases.json
│   ├── kb_articles.json
│   └── payment_config.json
├── docs/                   # Documentation deliverables
│   ├── architecture.md     # Architectural design & guardrails
│   ├── kpi_framework.md    # Production KPI framework
│   └── test_plan_summary.txt # Scope and production roadmap
└── README.md               # Setup and execution guide (this file)
```

---

## 5. Known Limitations
- **Thread-Lock Scope**: The database synchronization uses python `threading.Lock` which isolates concurrent requests in a single server process. For a multi-node horizontal scaling deployment, this lock must be replaced by a database-level lock (e.g. PostgreSQL `SELECT FOR UPDATE` or distributed lock like Redis Redlock).
- **PII Scrubbing**: The current prototype does not scrub PII before sending context to the LLM. In production, an input filter must mask sensitive numbers (credit cards, phone numbers).
- **Session Context Window**: The current backend session tracking does not store conversation history across multiple `/query` calls. It executes each user message as a stateless request, which is sufficient for single-turn compound commands, but would need an external redis-backed session store for multi-turn chat.
