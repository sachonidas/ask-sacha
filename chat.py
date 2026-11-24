"""Talk to the "Ask Luis" agent from the laptop.

    python chat.py           # voice: mic + speakers (Ctrl+C to end)
    python chat.py --text    # text chat in the terminal (empty line or Ctrl+D to end)

Both modes register the same client tool, so tool calls execute here, locally.
"""

import argparse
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
        self._last_reply = ""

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

    def _traced_tool(self, params: dict) -> dict:
        t0 = time.perf_counter()
        result = get_github_repo(params)
        call = {"params": params, "result": result, "ms": round((time.perf_counter() - t0) * 1000)}
        self.tool_calls.append(call)
        if self.verbose:
            print(f"       [tool get_github_repo({params}) -> {call['ms']} ms]")
        return result

    def _on_agent(self, text: str) -> None:
        self._last_reply = text
        if self.verbose:
            print(f"Agent: {text}")
        self._reply.set()

    def start(self) -> None:
        self.conversation.start_session()

    def wait_reply(self, timeout: float = 60) -> str | None:
        ok = self._reply.wait(timeout)
        self._reply.clear()
        return self._last_reply if ok else None

    def ask(self, text: str, timeout: float = 60) -> tuple[str | None, float]:
        """Send a text message and block until the agent answers. Returns (reply, seconds)."""
        self._reply.clear()
        t0 = time.perf_counter()
        self.conversation.send_user_message(text)
        reply = self.wait_reply(timeout)
        return reply, time.perf_counter() - t0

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
                _, secs = session.ask(line)
                print(f"       [{secs:.1f} s]")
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
