from google.adk import Agent
from google.adk.tools import google_search  # The Google Search tool

import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from callback_logging import log_query_to_model, log_model_response


root_agent = Agent(
    name="google_search_agent",
    description="Answer questions using Google Search.",
    model=os.getenv("MODEL"),
    instruction="You are an expert researcher. You stick to the facts.",
    before_model_callback=log_query_to_model,
    after_model_callback=log_model_response,
    tools=[google_search],
)
