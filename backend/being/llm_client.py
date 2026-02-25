"""LLM client for Being system."""

import os
import json
from typing import Optional, AsyncGenerator
import aiohttp
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class LLMClient:
    """Client for calling LLM APIs (OpenAI-compatible format)."""

    def __init__(
        self,
        base_url: str = "https://api.moonshot.cn/v1",
        api_key: Optional[str] = None,
        model: str = "kimi-k2.5"
    ):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key or os.environ.get("MOONSHOT_API_KEY", "")
        self.model = model

    async def complete(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        stream: bool = False
    ) -> str:
        """
        Call LLM API with messages.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate (None for no limit)
            stream: Whether to stream the response

        Returns:
            Generated text response
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": stream
        }
        # Only add max_tokens if it's not None
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        logger.info(f"[LLM Call] Model: {self.model}, Messages: {len(messages)}")

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[LLM Error] Status: {response.status}, Error: {error_text}")
                    raise Exception(f"LLM API error {response.status}: {error_text}")

                data = await response.json()
                logger.debug(f"[LLM Raw Response] {json.dumps(data, ensure_ascii=False)[:500]}")
                content = data["choices"][0]["message"].get("content", "")
                if content is None:
                    content = ""
                    logger.warning("[LLM Response] Content is None, returning empty string")
                logger.info(f"[LLM Response] Length: {len(content)} chars, Content: {content[:100] if content else '(empty)'}")
                # Return both content and raw response for logging
                return {"content": content, "raw_response": data}

    async def complete_with_tools(
        self,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None
    ) -> dict:
        """
        Call LLM API with tool support.

        Returns:
            Dict with 'content' and optionally 'tool_calls'
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature
        }
        # Only add max_tokens if it's not None
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        logger.info(f"[LLM Call with Tools] Model: {self.model}, Messages: {len(messages)}, Tools: {len(tools) if tools else 0}")

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[LLM Error] Status: {response.status}, Error: {error_text}")
                    raise Exception(f"LLM API error {response.status}: {error_text}")

                data = await response.json()
                message = data["choices"][0]["message"]

                content = message.get("content", "")
                tool_calls = message.get("tool_calls", [])
                logger.info(f"[LLM Response] Content length: {len(content)} chars, Tool calls: {len(tool_calls)}")

                result = {
                    "content": content,
                    "tool_calls": tool_calls
                }
                return result


class BeingLLM:
    """LLM interface specifically for Being decision making."""

    def __init__(self, llm_client: LLMClient):
        self.client = llm_client

    async def generate_response(
        self,
        being_id: str,
        identity: str,
        memory_context: dict,
        new_messages: list[str],
        available_tools: Optional[list[dict]] = None
    ) -> dict:
        """
        Generate a response from the Being based on context.

        Returns:
            Dict with 'type' ('message' or 'tool_call'), 'content', and optional 'tool_calls'
        """
        # Build system prompt
        system_prompt = self._build_system_prompt(being_id, identity, memory_context)

        # Build messages
        messages = [
            {"role": "system", "content": system_prompt}
        ]

        # Add memory context as context message
        if memory_context.get('raw_cache'):
            recent_history = "\n".join([
                f"- {p.get('source', 'unknown')}: {p.get('content', '')}"
                for p in memory_context['raw_cache']
            ])
            messages.append({
                "role": "user",
                "content": f"Recent conversation history:\n{recent_history}"
            })

        # Add the new messages
        for msg in new_messages:
            messages.append({"role": "user", "content": msg})

        # Add instruction to respond
        messages.append({
            "role": "user",
            "content": "Please respond as yourself. Be natural and conversational."
        })

        try:
            logger.info(f"[BeingLLM] Generating response for {being_id}, messages: {len(messages)}")

            if available_tools:
                result = await self.client.complete_with_tools(
                    messages=messages,
                    tools=available_tools,
                    temperature=1.0,
                    max_tokens=2000
                )

                if result.get("tool_calls"):
                    logger.info(f"[BeingLLM] Response includes {len(result['tool_calls'])} tool calls")
                    return {
                        "type": "tool_call",
                        "content": result["content"],
                        "tool_calls": result["tool_calls"]
                    }
                else:
                    return {
                        "type": "message",
                        "content": result["content"]
                    }
            else:
                content = await self.client.complete(
                    messages=messages,
                    temperature=1.0,
                    max_tokens=2000
                )
                return {
                    "type": "message",
                    "content": content
                }

        except Exception as e:
            logger.error(f"[BeingLLM] Error generating response: {e}")
            return {
                "type": "message",
                "content": f"I'm sorry, I encountered an error processing your message. Error: {str(e)[:100]}"
            }

    def _build_system_prompt(
        self,
        being_id: str,
        identity: str,
        memory_context: dict
    ) -> str:
        """Build the system prompt for the Being."""
        prompt_parts = [
            f"You are {being_id}, an AI entity with memory and perception.",
            "",
            "=== YOUR IDENTITY ===",
            identity,
            "",
            "=== YOUR MEMORY ===",
            "You have three layers of memory:",
        ]

        if memory_context.get('eternal_memory'):
            prompt_parts.append(f"[Core Identity]: {memory_context['eternal_memory'][:500]}")

        if memory_context.get('complex_memory'):
            prompt_parts.append(f"[Important Patterns]: {memory_context['complex_memory'][:500]}")

        if memory_context.get('simple_memory'):
            prompt_parts.append(f"[Recent Context]: {memory_context['simple_memory'][:500]}")

        prompt_parts.extend([
            "",
            "=== INSTRUCTIONS ===",
            "1. Respond naturally and helpfully",
            "2. Reference your memory when relevant",
            "3. Maintain consistent personality",
            "4. Be aware that you are an AI entity in a simulated world",
            "",
            f"Current Beat: {memory_context.get('current_beat', 0)}",
            f"Active Conversations: {memory_context.get('active_conversations', [])}"
        ])

        return "\n".join(prompt_parts)
