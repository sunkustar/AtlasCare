import os
import uuid
import time
from dotenv import load_dotenv
import agent

# Load environment variables
load_dotenv()

def main():
    if not os.environ.get("GROQ_API_KEY") or os.environ.get("GROQ_API_KEY") == "your-groq-api-key-here":
        print("Error: GROQ_API_KEY is not set correctly in your .env file.")
        return

    print("="*60)
    print("Project AtlasCare - Live Interactive Agent Demo")
    print("="*60)
    print("Type your queries below (e.g. tracking, cancellation, refund).")
    print("Type 'exit' or 'quit' to stop.\n")

    session_id = f"demo-session-{uuid.uuid4().hex[:6]}"

    while True:
        try:
            user_input = input("\nYou: ")
            if user_input.strip().lower() in ['exit', 'quit']:
                break
            if not user_input.strip():
                continue
                
            trace_id = f"trc-{uuid.uuid4().hex[:8]}"
            start_time = time.time()
            
            print("\n[Thinking...]")
            response_text, tool_calls = agent.execute_agent_loop(
                user_message=user_input,
                session_id=session_id,
                trace_id=trace_id
            )
            latency_ms = int((time.time() - start_time) * 1000)
            
            print(f"\nAtlasCare: {response_text}")
            print("-" * 60)
            print("Trace Auditing Info:")
            print(f"  - Trace ID: {trace_id}")
            print(f"  - Latency: {latency_ms}ms")
            print(f"  - Tool Calls Executed ({len(tool_calls)}):")
            for i, tc in enumerate(tool_calls, 1):
                # Format output preview
                out_preview = str(tc['output'])
                if len(out_preview) > 100:
                    out_preview = out_preview[:100] + "..."
                print(f"    {i}. {tc['tool']} -> Input: {tc['input']} -> Output: {out_preview} -> Status: {tc['status']}")
            print("="*60)
        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    main()
