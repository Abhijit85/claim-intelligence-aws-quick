import os

from langchain_aws import ChatBedrock
from langchain_core.messages import HumanMessage, SystemMessage

from src.config import load_project_env

load_project_env()

llm = ChatBedrock(
    model=os.getenv(
        "BEDROCK_MODEL_ID", "us.anthropic.claude-3-7-sonnet-20250219-v1:0"
    ),
    temperature=0.7,
    max_tokens=2048,
    streaming=False,
    region_name=os.getenv("AWS_REGION", "us-east-1"),
)


def summarize_claim_context(prompt: str) -> str:
    """Generate a short claims recommendation or summary using Bedrock."""

    messages = [
        SystemMessage(
            content=(
                "You are a senior life and disability claims analyst. Provide a concise, "
                "well-structured markdown response grounded in the supplied claim facts, "
                "similar claims, and adjudication guidelines. Use bullet points where "
                "helpful and do not ask the user questions."
            )
        ),
        HumanMessage(content=prompt),
    ]
    response = llm.invoke(messages)
    return response.content
