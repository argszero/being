# Being System

An AI entity architecture with memory, perception, and world-transformation capabilities.

## Architecture Overview

Being represents the evolution:
- **LLM** → Thinking/Mind
- **Agent** → Action/Body
- **Skill** → Abilities/Capabilities
- **Being** → Complete Entity/Existence

### Core Components

1. **Three-Layer Memory System**
   - Simple Memory: Fast-decay view (updated every 16 beats)
   - Complex Memory: Medium-decay view (updated every 256 beats + LLM-triggered)
   - Eternal Memory: Slow-decay view (LLM-triggered only)

2. **Time Model: Beats**
   - Beat = Perception + Memory Update + Response
   - Serial execution (one Being active at a time)
   - Round-robin scheduling

3. **Perception History**
   - Append-only log of all perceptions
   - Source of truth for memory compression
   - JSON Lines format

4. **Timeline Orchestrator**
   - Beat-based activation scheduler
   - Manages Being lifecycle (activation-freeze cycles)

## Project Structure

```
being/
├── backend/           # Python FastAPI backend
│   ├── api/          # HTTP API and SSE endpoints
│   ├── being/        # Core Being implementation
│   │   └── memory/   # Three-layer memory system
│   ├── timeline/     # Timeline orchestration
│   ├── tools/        # Tool registry
│   └── main.py       # FastAPI entry point
├── frontend/         # React + Vite + TypeScript
│   └── src/
│       ├── components/
│       ├── hooks/
│       └── styles/
└── config/           # Configuration files
    ├── models.json
    ├── system.json
    └── beings/
```

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 18+
- Anthropic API key (optional, for LLM features)

### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

### Usage

1. Open http://localhost:3000 in your browser
2. Create a Universe
3. Create a Being
4. Start the Timeline
5. Send messages to your Being

## Configuration

### Models Configuration (`config/models.json`)

Configure AI models including:
- Anthropic Claude
- OpenAI GPT
- Local models for memory compression

### System Configuration (`config/system.json`)

Configure:
- Timeline scheduling
- Storage settings
- Monitoring and logging
- Security settings

### Being Configuration (`config/beings/assistant.json`)

Configure individual Beings:
- Model settings
- Memory compression profiles
- Tool permissions
- Identity configuration

## API Endpoints

### Universe Management
- `POST /api/universes` - Create a Universe
- `GET /api/universes` - List all Universes
- `GET /api/universes/{id}` - Get Universe details

### Being Management
- `POST /api/universes/{id}/beings` - Create a Being
- `GET /api/universes/{id}/beings` - List all Beings
- `GET /api/universes/{id}/beings/{being_id}` - Get Being details

### Messaging
- `POST /api/universes/{id}/beings/{being_id}/messages` - Send message
- `GET /api/universes/{id}/beings/{being_id}/perceptions` - Get perceptions

### Timeline Control
- `POST /api/universes/{id}/timeline/start` - Start timeline
- `POST /api/universes/{id}/timeline/stop` - Stop timeline
- `GET /api/universes/{id}/timeline/status` - Get status

### SSE Events
- `/api/sse/universes/{id}/beings/{being_id}/events` - Subscribe to Being events
- `/api/sse/universes/{id}/beings/{being_id}/stream` - Stream perceptions

## Storage

All data is stored in the file system at `~/.being/`:

```
~/.being/
├── universes/
│   └── {universe-id}/
│       ├── universe.json
│       ├── timeline/
│       └── beings/
│           └── {being-id}/
│               ├── being.json
│               ├── perception_history.jsonl
│               └── memory/
│                   ├── simple/
│                   ├── complex/
│                   └── eternal/
```

## Development

### Running Tests

```bash
cd backend
pytest
```

### Architecture Decisions

1. **No Database**: File system only for simplicity and portability
2. **Serial Execution**: Only one Being active at a time (round-robin)
3. **16-ary Tree**: Memory compression structure for O(log₁₆ N) navigation
4. **Beat-Based Time**: Discrete time units instead of continuous time

## License

MIT License - See LICENSE file for details.
