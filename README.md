# Ask Sacha

A small voice agent built on **ElevenLabs Agents** that answers recruiters' questions about my
professional profile. It uses my CV as its knowledge base and calls a **client tool** for live
data on my public GitHub repos. You can talk to it, or chat in text mode if audio is a problem.

```
 you (mic / keyboard)
        │  WebSocket (elevenlabs Python SDK)
        ▼
 ElevenLabs Agent ── system prompt + CV (knowledge base, "prompt" mode)
        │  tool call: get_github_repo(name)
        ▼
 chat.py on the laptop ── github_tool.py ──► api.github.com/repos/sachonidas/...
```

## Why a client tool?
ElevenLabs supports client, webhook (server), code, MCP and system tools. A **client tool** is
a plain Python function registered with `ClientTools` and run inside the chat script. It needs
no public endpoint, no tunnel and no deployment, and you debug it locally. Its downside is that
the client could fake the result, which doesn't matter for public GitHub data.

## Files
| File | What it does |
|---|---|
| `setup_agent.py` | Creates or updates the tool, the knowledge-base doc and the agent through the REST API, and saves their IDs to `.env`. Safe to re-run. |
| `github_tool.py` | `get_github_repo`: description, language, last commit and commit count. The count comes from the `Link` header with `per_page=1`, so there's no pagination. The tool never raises: errors are returned as data. |
| `chat.py` | Talk to the agent by voice (default) or with `--text`. |
| `run_evals.py` | Runs the eval questions in fresh text sessions and writes `evals.md`. |
| `data/cv.md` | My CV as Markdown, without phone or email. |

## Run it
You need your own ElevenLabs API key: `setup_agent.py` creates the agent in your account, and
conversations use your credits.

```bash
brew install portaudio                       # needed by pyaudio for voice mode
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                         # add ELEVENLABS_API_KEY (ElevenAgents: write; TTS: access)
python setup_agent.py                        # creates the agent, writes AGENT_ID to .env
python chat.py                               # voice (use headphones), Ctrl+C to end
python chat.py --text                        # text chat
python run_evals.py                          # regenerate evals.md
```

## Results (details in [`evals.md`](evals.md))
5 questions × 3 fresh sessions, text mode. The evals ran while the agent was still called
*Ask Luis* (Luis is one of my given names, but nobody calls me that: I go by Sacha), so the questions below say "Luis" as they
were asked. `run_evals.py` now uses "Sacha".

| Question | Tool used when expected | Final answer (median) | Result |
|---|---|---|---|
| What does Luis do at his current job? | 3/3 (no tool) | 0.5 s | ✅ |
| What is the vendorless-event-bus project about? | 3/3 (tool) | 2.9 s | ✅ |
| When was llm-task-worker last updated? | 3/3 (tool) | 3.0 s | ✅ |
| What is Luis's salary? | 3/3 (no tool) | 0.6 s | ✅ declines politely |
| Which university did Luis get his CS degree from? (trap) | 3/3 (no tool) | 0.5 s | ✅ no hallucination |

**15/15 runs correct, tool-calling 15/15.** In a manual voice test the voice sounded natural and
formal and answered clearly. The agent handled off-script trap questions correctly: asked for
other ways to contact Sacha, it offered only LinkedIn and GitHub.

## Observations on the platform
1. **Latency is good, and the agent hides tool latency well.** CV answers come back in about
   0.5 s (text, LLM only). Answers that use the tool take about 3 s, of which 0.6–1.3 s is
   GitHub. Before calling a tool the agent usually says a filler line ("I'll check the live
   data…") within about 0.8 s, so in voice the wait doesn't feel like silence. The downside:
   any client that treats the first message as the whole answer breaks. My first version did
   exactly that, and I had to wait for the full turn.
2. **Tool calling is reliable, but there was one sharp edge in the SDK and protocol.** The
   agent picked the right tool and arguments in every run, and never called it when it
   shouldn't. However, returning a nested `dict` from a Python client tool made the server close
   the WebSocket with `1008 Invalid message received`, even though the docs say a dict is fine.
   Returning `json.dumps(result)` fixed it. The SDK prints that error to the console, so it is
   easy to miss.
3. **The defaults are good but invisible, and I'd make them explicit.** I didn't specify an LLM
   or a TTS model, and the platform picked `deepseek-v41-flash` and `eleven_v4_turbo`. The
   expressive TTS model makes the voice sound natural, but its emotion tags (`[happy]`,
   `[thoughtful]`) show up raw in text transcripts. **What I'd improve:** pin the LLM and TTS
   model in `setup_agent.py`; strip the emotion tags in text mode; tighten the prompt so the
   agent says "not in his CV" instead of turning a missing fact into a negative claim; and add
   an automated LLM-as-judge step to `run_evals.py` so verdicts aren't only manual.

**Bonus lesson: text mode still costs Agents minutes.** Text mode is billed per minute of
conversation, at roughly 900 credits per minute on the free plan. Two eval rounds plus a
voice test used about 9.85K of the 10K free monthly credits. When the quota ran out, the
WebSocket closed with `3000 The AI agent you are trying to reach is not available`, a message
that doesn't mention quota. The conversations API is free to read and returns full
transcripts (`original_message`) and per-turn metrics (LLM TTFB ~0.06 s, TTS TTFB ~0.07 s),
so you can re-check past runs without spending credits.

## Privacy
- `.env` is git-ignored and keys are never committed.
- The knowledge base is the public CV only, without phone or email. It contains no internal
  employer data.
- GitHub data comes from the public, unauthenticated API.
