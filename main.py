import time
import uuid
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from dotenv import load_dotenv

import agent

# Load environment variables
load_dotenv()

app = FastAPI(
    title="Project AtlasCare",
    description="Agentic AI Layer for Tier-1 Customer Support - Acme Retail Co.",
    version="1.0.0"
)

import json
import logging
import sys

# Configure structured JSON logging for SRE auditability
class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_entry = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        # Inject context fields if present
        for key in ["trace_id", "session_id", "latency_ms"]:
            if hasattr(record, key):
                log_entry[key] = getattr(record, key)
        return json.dumps(log_entry)

logger = logging.getLogger("atlascare")
logger.setLevel(logging.INFO)
log_handler = logging.StreamHandler(sys.stdout)
log_handler.setFormatter(JsonFormatter())
logger.addHandler(log_handler)

# REQUEST / RESPONSE MODELS

class QueryRequest(BaseModel):
    message: str = Field(..., description="The user query or statement")
    session_id: str = Field(..., description="The unique session identifier for tracking conversations")

    # Preloaded examples for Swagger UI to facilitate easy evaluation of target journeys
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "message": "Where is my order ORD-78321?",
                    "session_id": "session-j1-test"
                },
                {
                    "message": "Cancel item 2 from order ORD-78450, refund it to my HDFC card, and ship the other two items to my office address instead.",
                    "session_id": "session-j2-test"
                },
                {
                    "message": "I want a full refund of ₹42,000 for order ORD-78500, because the laptop arrived damaged.",
                    "session_id": "session-j3-test"
                }
            ]
        }
    }

class ToolCallTrace(BaseModel):
    tool: str = Field(..., description="The name of the tool called")
    input: Dict[str, Any] = Field(..., description="Arguments passed to the tool")
    output: Any = Field(..., description="Result returned by the tool")
    status: str = Field(..., description="Status of the tool call (success/failed)")

class TraceData(BaseModel):
    trace_id: str = Field(..., description="Unique trace identifier for debugging and auditing")
    session_id: str = Field(..., description="Session identifier")
    latency_ms: int = Field(..., description="Latency of the response in milliseconds")
    tool_calls: List[ToolCallTrace] = Field(default_factory=list, description="Sequence of tool calls executed")

class QueryResponse(BaseModel):
    response: str = Field(..., description="Final text response from the agent")
    trace: TraceData = Field(..., description="Execution trace of the request")

# ENDPOINTS

@app.get("/health")
def health_check():
    """Simple health check endpoint returning HTTP 200."""
    return {"status": "ok"}

@app.post("/query", response_model=QueryResponse)
def query_agent(request: QueryRequest):
    """
    Exposes the agent interface to receive queries, execute the multi-step loop,
    and return the trace metadata for auditability.
    """
    start_time = time.time()
    
    # Generate unique trace ID for this request
    trace_id = f"trc-{uuid.uuid4().hex[:8]}"
    
    try:
        # Run the agentic loop
        response_text, tool_calls = agent.execute_agent_loop(
            user_message=request.message,
            session_id=request.session_id,
            trace_id=trace_id
        )
    except Exception as e:
        # Capture critical errors in the loop as the final response to maintain HTTP 200 contract
        response_text = f"An unexpected system error occurred: {str(e)}"
        tool_calls = []
        
    latency_ms = int((time.time() - start_time) * 1000)
    
    # Audit log entry for SRE monitoring
    logger.info(
        f"Processed query for session {request.session_id}",
        extra={
            "trace_id": trace_id,
            "session_id": request.session_id,
            "latency_ms": latency_ms
        }
    )
    
    return QueryResponse(
        response=response_text,
        trace=TraceData(
            trace_id=trace_id,
            session_id=request.session_id,
            latency_ms=latency_ms,
            tool_calls=[
                ToolCallTrace(
                    tool=tc["tool"],
                    input=tc["input"],
                    output=tc["output"],
                    status=tc["status"]
                ) for tc in tool_calls
            ]
        )
    )

if __name__ == "__main__":
    import uvicorn
    # Allow running directly for development/testing
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
