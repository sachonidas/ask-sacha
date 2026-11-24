# Ask Luis

Voice agent built on ElevenLabs Agents that answers questions about Luis's professional profile
(CV as knowledge base) and looks up his public GitHub repos via a client tool.

_Work in progress — full instructions and results coming._

## Setup

```bash
brew install portaudio                 # needed by pyaudio (voice mode)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                   # then paste your ELEVENLABS_API_KEY
```
