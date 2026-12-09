import sys
sys.stdout.reconfigure(encoding='utf-8')

import os

from openrouter import OpenRouter
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(env_path)
api_key = os.getenv("OPENROUTER_API_KEY")
if not api_key:
    raise ValueError("OPENROUTER_API_KEY not found in environment variables.")

client = OpenRouter(api_key=api_key)
MODEL = "google/gemini-3.5-flash-lite"

def chat(user_message: str) -> str:
    response = client.chat.send(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a very helpful assistant that is helping a college student gather their assignments and create a study plan."},
            {"role": "user", "content": user_message},
        ],
    )
    return response.choices[0].message.content or ""

if __name__ == "__main__":
    print(f"Coach Cram ({MODEL}) is ready to help you with your assignments and study plan! - ctrl+c to quit")
    try:
        while True:
            question = input("\nYou: ")
            print("\nCoach Cram: ", chat(question))
    except (EOFError, KeyboardInterrupt):
        print("\nGoodbye!")
