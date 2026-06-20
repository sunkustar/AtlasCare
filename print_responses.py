import uuid
from dotenv import load_dotenv

load_dotenv()

import agent
from repeatability_test import reset_db_j2

def print_j2_answers(runs=3):
    query = "Cancel item 2 from order ORD-78450, refund it to my HDFC card, and ship the other two items to my office address instead."
    print(f"Running J2 query {runs} times to show the exact final answers returned by Llama 3.1 8B:\n")
    
    for i in range(1, runs + 1):
        reset_db_j2()
        session_id = f"print-session-{i}"
        trace_id = f"trc-{uuid.uuid4().hex[:8]}"
        
        response_text, _ = agent.execute_agent_loop(
            user_message=query,
            session_id=session_id,
            trace_id=trace_id
        )
        
        print(f"--- RUN {i} ---")
        print(f"Response: {response_text}")
        print("-" * 50)

if __name__ == "__main__":
    print_j2_answers()
