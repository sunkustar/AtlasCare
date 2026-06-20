import os
import sys
import uuid
import json
from dotenv import load_dotenv

# Reconfigure stdout to handle unicode emojis and characters (e.g. Rupee symbol)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

# Load environment variables
load_dotenv()

if not os.environ.get("GROQ_API_KEY"):
    print("Warning: GROQ_API_KEY is not set in your environment or .env file.")
    print("Please set the GROQ_API_KEY environment variable before running.")
    sys.exit(1)

# Import agent and database utilities
import agent
import db

def run_mock_query(query: str, session_id: str = "mock-session"):
    print("=" * 60)
    # Safely print or fall back
    try:
        print(f"USER QUERY: {query}")
    except UnicodeEncodeError:
        print(f"USER QUERY: {query.encode('ascii', 'replace').decode('ascii')}")
    print(f"SESSION ID: {session_id}")
    print("=" * 60)
    
    trace_id = f"trc-{uuid.uuid4().hex[:8]}"
    
    print("Executing agent loop...")
    response_text, tool_calls = agent.execute_agent_loop(
        user_message=query,
        session_id=session_id,
        trace_id=trace_id
    )
    
    print("\n--- FINAL AGENT RESPONSE ---")
    try:
        print(response_text)
    except UnicodeEncodeError:
        print(response_text.encode('ascii', 'replace').decode('ascii'))
    
    print("\n--- TOOL CALLS EXECUTED ---")
    if not tool_calls:
        print("No tool calls were executed.")
    else:
        for idx, call in enumerate(tool_calls, 1):
            print(f"\n[{idx}] Tool: {call['tool']} ({call['status'].upper()})")
            print(f"    Input:  {json.dumps(call['input'])}")
            try:
                print(f"    Output: {json.dumps(call['output'])}")
            except UnicodeEncodeError:
                print(f"    Output: {json.dumps(call['output']).encode('ascii', 'replace').decode('ascii')}")
    print("=" * 60)

if __name__ == "__main__":
    # Feel free to change the query or run multiple queries
    default_query = "Where is my order ORD-78321?"
    
    # If a query is passed as a command-line argument, use it
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = default_query
        
    run_mock_query(query)
