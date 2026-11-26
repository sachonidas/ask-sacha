"""Talk to the "Ask Sacha" agent from the laptop.

    python chat.py           # voice: mic + speakers (Ctrl+C to end)
    python chat.py --text    # text chat in the terminal (empty line or Ctrl+D to end)

Both modes register the same client tool, so tool calls execute here, locally.
"""

import argparse
import json
import os
import signal
import threading
import time

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import ClientTools, Conversation

from github_tool import get_github_repo

load_dotenv()


class Session:
    """Thin wrapper that records tool calls and per-turn latency."""

    def __init__(self, voice: bool, verbose: bool = True):
        self.verbose = verbose
        self.tool_calls: list[dict] = []
        self._reply = threading.Event()
        self._replies: list[str] = []
        self._tool_running = False
        self._last_event = 0.0

        tools = ClientTools()
        tools.register("get_github_repo", self._traced_tool)

        audio = None
        if voice:
            from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

            audio = DefaultAudioInterface()

        api_key = os.environ["ELEVENLABS_API_KEY"]
        self.conversation = Conversation(
            ElevenLabs(api_key=api_key),
            os.environ["AGENT_ID"],
            requires_auth=True,
            # No audio interface -> the SDK requests text_only mode for this session.
            audio_interface=audio,
            client_tools=tools,
            callback_agent_response=self._on_agent,
            callback_user_transcript=lambda t: print(f"You:   {t}") if voice else None,
            callback_latency_measurement=lambda ms: print(f"       [latency {ms} ms]") if voice else None,
        )

    def _traced_tool(self, params: dict) -> str:
        self._tool_running = True
        t0 = time.perf_counter()
        try:
            result = get_github_repo(params)
        finally:
            self._tool_running = False
            self._last_event = time.perf_counter()
        call = {"params": params, "result": result, "ms": round((time.perf_counter() - t0) * 1000)}
        self.tool_calls.append(call)
        if self.verbose:
            print(f"       [tool get_github_repo({params}) -> {call['ms']} ms]")
        # Send the result as a JSON string: a nested dict in `result` was rejected
        # by the server with WebSocket close 1008 "Invalid message received".
        return json.dumps(result)

    def _on_agent(self, text: str) -> None:
        self._replies.append(text)
        self._last_event = time.perf_counter()
        if self.verbose:
            print(f"Agent: {text}")
        self._reply.set()

    def start(self) -> None:
        self.conversation.start_session()

    def wait_reply(self, timeout: float = 60, quiet: float = 4.0) -> dict:
        """Wait for the agent to finish its turn.

        The agent may speak several times per turn, e.g. a filler ("let me check...")
        before a tool call and the real answer after it. So after the first message we
        keep listening until no tool is running and nothing new arrived for `quiet` s.
        """
        t0 = time.perf_counter()
        first_at = None
        if self._reply.wait(timeout):
            first_at = time.perf_counter() - t0
            while time.perf_counter() - t0 < timeout:
                if not self._tool_running and time.perf_counter() - self._last_event > quiet:
                    break
                time.sleep(0.1)
        replies, self._replies = self._replies, []
        self._reply.clear()
        return {
            "replies": replies,
            "first_reply_s": first_at,
            "final_reply_s": (self._last_event - t0) if replies else None,
        }

    def ask(self, text: str, timeout: float = 60) -> dict:
        """Send a text message and block until the agent's turn is over."""
        self._replies.clear()
        self._reply.clear()
        self.conversation.send_user_message(text)
        return self.wait_reply(timeout)

    def end(self) -> str | None:
        self.conversation.end_session()
        return self.conversation.wait_for_session_end()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="text chat instead of voice")
    args = parser.parse_args()

    session = Session(voice=not args.text)
    session.start()

    if args.text:
        session.wait_reply(15)  # first message
        try:
            while line := input("You:   ").strip():
                turn = session.ask(line)
                if turn["replies"]:
                    print(f"       [first reply {turn['first_reply_s']:.1f} s, final {turn['final_reply_s']:.1f} s]")
                else:
                    print("       [no reply]")
        except (EOFError, KeyboardInterrupt):
            pass
        conversation_id = session.end()
    else:
        print("Speak now. Ctrl+C to end.")
        signal.signal(signal.SIGINT, lambda *_: session.conversation.end_session())
        conversation_id = session.conversation.wait_for_session_end()

    print(f"\nConversation ID: {conversation_id}")


if __name__ == "__main__":
    main()
