# RateXAI Trading Chat

AI-powered trading control plane built on Chainlit. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational chat interface with rich widget cards.

**Version:** 0.2.0

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    Chat Layer                        │
│  (analysis, plans, confirms, monitoring, widgets)    │
│                                                      │
│  Chainlit UI  ←→  Agent Personas  ←→  Templates     │
└──────────────┬──────────────────────┬───────────────┘
               │                      │
               ▼                      ▼
┌──────────────────────┐  ┌───────────────────────────┐
│   Financial Layer    │  │      MCP Context Bus      │
│  (execution +        │  │  (unified data from all   │
│   accounting)        │  │   providers)              │
│                      │  │                           │
│  Orders, Balances,   │  │  Technical, On-chain,     │
│  PnL, Positions      │  │  News, Portfolio,         │
│                      │  │  Execution State          │
└──────────────────────┘  └───────────────────────────┘
```

### V7.0 Core Flow

```
Select Token → Auto-Widgets Dashboard → Setup Card → Confirm → Execute
```

## Features

- **5 Agent Personas** — Scalper, Day Trader, Swing, Researcher, Institutional — each with specialized horizons, timeframes, and trading rules
- **5-Screen Smart Onboarding** — Risk profile, trading style, goals, risk management defaults — auto-generates full working config
- **14+ Widget Types** — Market Mood, Whale Tracker, Token On-chain, Narrative Pulse, Portfolio Analysis, BTC Analysis, and more
- **Credit Economy** — Tiered monetization with free daily credits, deposit bonuses, and Pro/Elite subscriptions
- **Use Case Templates** — Natural language triggers mapped to structured widget+action flows
- **Library Package** — Embeddable `trading_chat` client for platform integration
- **Phase 4 Integrations** — Graphiti episodic memory, Knowledge Base, 5 MCP server types, RLM

## Project Structure

```
TradingAgenticChat/
├── app.py                      # Main Chainlit application
├── pyproject.toml              # Project config & dependencies
├── .env.example                # Environment variable template
├── chainlit.md                 # Chainlit welcome markdown
├── .chainlit/config.toml       # Chainlit UI configuration
│
├── agents/                     # Trading agent personas
│   ├── base.py                 # BaseAgent ABC with LLM integration
│   ├── factory.py              # Agent factory (style → persona mapping)
│   ├── scalper_agent.py        # Scalper (2h–24h horizon)
│   ├── day_trader_agent.py     # Day Trader (1–7d horizon)
│   ├── swing_agent.py          # Swing Trader (1–4w horizon)
│   ├── researcher_agent.py     # Researcher (analysis-only)
│   ├── institutional_agent.py  # Institutional (3–12mo horizon)
│   ├── trade_plan_agent.py     # Trade plan generation helpers
│   └── position_agent.py       # Live position evaluation
│
├── models/                     # Pydantic data models
│   ├── user_profile.py         # UserProfile, RiskConfig, AnalysisConfig
│   ├── trade_plan.py           # TradePlan, EntryOrder, TakeProfitLevel
│   ├── position.py             # Position, OrderState, ExecutionStatus
│   ├── asset.py                # Asset (symbol, chain, pair)
│   └── widgets.py              # All widget card models (14+ types)
│
├── onboarding/                 # Smart onboarding system
│   ├── flow.py                 # 5-screen interactive onboarding
│   └── auto_config.py          # Auto-config generator from inputs
│
├── credits/                    # Credit economy
│   └── manager.py              # CreditManager, costs, tiers, access
│
├── context/                    # Context snapshot system
│   ├── snapshot.py             # ContextSnapshot builder
│   └── providers/              # Data source providers
│       ├── technical.py        # TA indicators, levels, trend
│       ├── onchain.py          # Whale data, supply distribution
│       ├── news.py             # Headlines, sentiment
│       ├── portfolio.py        # Balances, exposure, risk budget
│       └── execution.py        # Active orders, positions
│
├── mcp/                        # Model Context Protocol
│   └── orchestrator.py         # Widget data aggregation
│
├── widgets/                    # Widget renderers (Chainlit markdown)
│   ├── quick_stats_widget.py
│   ├── flow_pressure_widget.py
│   ├── market_mood_widget.py
│   ├── levels_widget.py
│   ├── indicators_widget.py
│   ├── whale_tracker_widget.py
│   ├── token_onchain_widget.py
│   ├── narrative_pulse_widget.py
│   ├── portfolio_analysis_widget.py
│   ├── btc_analysis_widget.py
│   ├── setup_widget.py
│   ├── trade_plan_widget.py
│   ├── snapshot_widget.py
│   ├── position_widget.py
│   └── onboarding_widget.py
│
├── templates/                  # Use case template system
│   └── registry.py             # Template matching & registry
│
├── execution/                  # Financial layer interface
│   └── financial_layer.py      # Order execution client
│
├── integrations/               # Phase 4 integrations
│   ├── base.py                 # BaseIntegration ABC
│   ├── graphiti.py             # Graphiti episodic memory
│   ├── knowledge_base.py       # Knowledge base service
│   ├── mcp_servers.py          # 5 MCP server types
│   └── rlm.py                  # RLM integration
│
├── trading_chat/               # Library package (embeddable client)
│   ├── __init__.py             # Public API exports
│   ├── client.py               # TradingChatClient
│   ├── config.py               # TradingChatConfig
│   └── types.py                # Re-exported types
│
└── tests/                      # Test suite
    ├── test_agents.py
    ├── test_auto_config.py
    ├── test_credits.py
    ├── test_integrations.py
    ├── test_library.py
    ├── test_position.py
    ├── test_snapshot.py
    ├── test_templates.py
    ├── test_trade_plan.py
    ├── test_v7_widgets.py
    └── test_widgets.py
```

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Chat UI | Chainlit 2.0+ |
| LLM | Anthropic Claude (via `anthropic` SDK) |
| Data Models | Pydantic 2.0+ |
| HTTP Client | httpx |
| Linting | Ruff |
| Testing | pytest + pytest-asyncio |

## Quick Start

```bash
# Clone the repository
git clone <repo-url>
cd TradingAgenticChat

# Install dependencies
pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run the application
chainlit run app.py
```

The application starts at `http://localhost:8000` with a dark-themed trading terminal UI.

## Environment Variables

| Variable | Description | Required |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude API key for LLM agent reasoning. Without it, agents use rule-based demo plans | No |
| `FINANCIAL_LAYER_URL` | Financial execution layer API URL | No |
| `FINANCIAL_LAYER_API_KEY` | API key for the financial layer | No |
| `MARKET_DATA_URL` | Market data provider URL | No |
| `ONCHAIN_DATA_URL` | On-chain data provider URL | No |
| `NEWS_DATA_URL` | News data provider URL | No |
| `CHAINLIT_AUTH_SECRET` | Chainlit authentication secret | No |

All services have stub/demo implementations, so the application runs fully without external services configured.

## Agent Personas

The system selects an agent persona based on the user's trading style from onboarding:

| Persona | Horizon | Default Timeframes | Style Mapping | Focus |
|---|---|---|---|---|
| **Scalper** | 2h–24h | 1m, 5m, 15m | `scalp` | Tight stops (1 ATR), quick entries/exits |
| **Day Trader** | 1–7 days | 15m, 1h, 4h | `day`, `intraday` | Intraday structure, 1.5–2 ATR stops |
| **Swing** | 1–4 weeks | 4h, 1d, 1w | `swing` | Trend following, 2.5 ATR structure stops |
| **Researcher** | Analysis-only | 1d, 1w, 1M | Goals: `learn`/`narratives` | Deep research, no execution |
| **Institutional** | 3–12 months | 1d, 1w, 1M | `long`, `position` | Macro thesis, wide 4 ATR stops |

Each agent uses Claude to generate structured JSON trade plans. Without an API key, a rule-based fallback produces demo plans.

## Widget System

### Dashboard Widgets (V7.0 Auto-Widgets)

| Widget | Description |
|---|---|
| **QUICK_STATS** | Price, 24h change, volume, market cap, ATH, rank, supply, FDV |
| **FLOW_PRESSURE** | Real-time buy/sell pressure across 5m/1h/4h/24h, overall bias, large orders |
| **MARKET_MOOD** | Sentiment score (0–100), fear/greed signals, components (funding, liquidations, RSI) |
| **LEVELS** | Key support/resistance with strength, touch count, and source (structure/fibo/pivot) |
| **INDICATORS** | 12 technical indicators with buy/sell/neutral signals per timeframe |
| **WHALE_TRACKER** | Supply distribution, 24h net flow, notable whale transactions with signals |

### Analysis & Reporting Widgets

| Widget | Description |
|---|---|
| **TOKEN_ONCHAIN** | Creator info, buy/sell pressure, risk flags, safety score (0–100) |
| **NARRATIVE_PULSE** | Sector catalysts, movers (leader/follow/lagging), patterns, suggested plays |
| **PORTFOLIO_ANALYSIS** | Holdings breakdown, MTD change, risk notes, rebalance suggestions |
| **BTC_ANALYSIS** | Comprehensive report: sentiment, dominance, RSI, key levels, scenario probabilities |

### Trade & Position Widgets

| Widget | Description |
|---|---|
| **SETUP_CARD** | V7.0 trade setup: entries, stop-loss, take-profits, R:R, thesis, invalidation |
| **POSITION_STATUS** | Live position: entry avg, PnL, order states, risk warnings, suggestions |
| **SNAPSHOT** | Full context summary: technical, on-chain, news, risk flags, portfolio |
| **ONBOARDING_SUMMARY** | User profile: risk, style, goals, configs |

## Credit Economy

### Subscription Tiers

| Tier | Price | Daily Credits | Access Level |
|---|---|---|---|
| **Free** (no deposit) | — | 10/day | Basic tasks only |
| **Free** ($100+ deposit) | — | 50/day | Basic tasks + trade execution |
| **Pro** | $29/mo | Unlimited | Basic + Standard + Advanced |
| **Elite** | $99/mo | Unlimited | All tasks including Premium |

### Credit Costs

| Cost | Credits | Task Types |
|---|---|---|
| Free | 0 | News alerts, on-chain events, DEX alerts |
| Basic | 1 | Market mood, price check, flow pressure |
| Standard | 2–3 | Whale tracker, setup, narrative pulse, token on-chain |
| Advanced | 5 | Full analysis, portfolio review, trade plan |
| Premium | 10 | Deep research report, rebalance execution |

Trade execution requires a minimum $50 deposit (non-custodial, via OKX DEX).

## Use Case Templates

Natural language triggers automatically route to structured flows:

| Template | Triggers | Cost | Description |
|---|---|---|---|
| **sentiment** | "market mood", "sentiment on $X" | 1 cr | Social sentiment, funding rates, fear/greed |
| **whale_tracker** | "show whales", "smart money" | 2 cr | Supply distribution, whale flows, notable txs |
| **daily_alpha** | "today's alpha", "daily brief" | 2 cr | Top movers + narratives + setup cards |
| **token_safety** | "is $TOKEN safe?", "rug check" | 3 cr | On-chain deep dive, safety score, risk flags |
| **portfolio_analysis** | "analyze my portfolio" | 5 cr | Holdings, allocation, risk, rebalance |
| **btc_analysis** | "analyze btc", "bitcoin analysis" | 5 cr | Comprehensive BTC report with scenarios |
| **narrative** | "what's trending", "narratives" | 3 cr | Weekly catalysts, sector movement |
| **rebalance** | "rebalance", "adjust portfolio" | 10 cr | Calculate and execute rebalance trades |

## Chat Commands

| Command | Aliases | Cost | Description |
|---|---|---|---|
| `dashboard` | `dash`, `widgets`, `overview` | Free | Auto-widget dashboard for selected token |
| `analyze` | `analysis`, `snapshot`, `context` | 5 cr | Full context snapshot with all data sources |
| `plan` | `trade`, `trade plan`, `setup` | 5 cr | AI-generated trade plan with setup card |
| `status` | `position`, `positions` | Free | Show all active position statuses |
| `settings` | `profile`, `config` | Free | Display onboarding profile summary |
| `feed` | `global`, `global feed` | Free | Live events: on-chain, news, setups |
| `credits` | `balance` | Free | Show current credit balance |

Unrecognized messages are handled through keyword-based intent detection or a help menu.

## Library API

The `trading_chat` package provides an embeddable client for platform integration:

```python
from trading_chat import TradingChatClient, TradingChatConfig

# Initialize
config = TradingChatConfig(anthropic_api_key="sk-ant-...")
client = TradingChatClient(config)

# Create user profile from onboarding inputs
profile = client.create_profile(
    user_id="user-123",
    style="day",           # scalp, day, intraday, swing, long, position
    risk="balanced",       # conservative, balanced, aggressive
    goals=["opportunities", "protect"],
)

# Get the appropriate agent persona
agent = client.get_agent(profile)  # → DayTraderAgent

# Build a context snapshot
snapshot = await client.build_snapshot("ETH", profile)

# Generate a trade plan
plan = await agent.generate_plan(snapshot, profile)

# Get auto-widget dashboard
dashboard = await client.get_dashboard("ETH")
# Returns: {"QUICK_STATS": ..., "FLOW_PRESSURE": ..., "MARKET_MOOD": ..., ...}

# Fetch individual widgets
mood = await client.get_widget("MARKET_MOOD", "BTC")
whales = await client.get_widget("WHALE_TRACKER", "ETH")

# Execute a confirmed trade plan
position = await client.execute_plan(plan)

# Position management
await client.modify_stop(position.position_id, new_price=3200.0)
await client.partial_close(position.position_id, close_pct=50.0)
await client.cancel_position(position.position_id)

# Credit management
can_trade = client.credit_manager.can_afford(profile, "trade_plan")
```

### Configuration

```python
TradingChatConfig(
    anthropic_api_key="",           # Claude API key (optional — enables LLM agents)
    financial_layer_url="",         # Execution API endpoint
    financial_layer_api_key="",     # Execution API key
    mcp_endpoints={},               # MCP server URLs (onchain, market, trading, social, indicators)
    knowledge_base_url="",          # Phase 4 knowledge base
    graphiti_url="",                # Graphiti memory service
    default_assets=["BTC", "ETH", "SOL", "BNB", "ARB"],
    debug=False,
)
```

## Integrations (Phase 4)

| Integration | Module | Description |
|---|---|---|
| **Graphiti** | `integrations/graphiti.py` | Episodic memory — persists trade outcomes, user preferences, agent feedback across sessions |
| **Knowledge Base** | `integrations/knowledge_base.py` | Structured knowledge retrieval for agent reasoning |
| **MCP Servers** | `integrations/mcp_servers.py` | 5 server types: On-chain, Market, Trading, Social, Indicators |
| **RLM** | `integrations/rlm.py` | Reinforcement learning from market feedback |

### MCP Server Types

| Server | Data Provided |
|---|---|
| **On-chain** | Whale transactions, smart money, DEX volume, liquidity, token safety |
| **Market** | Price, orderbook, funding rate, liquidations, open interest |
| **Trading** | Order execution, positions, orders, fills, balances |
| **Social** | Sentiment score, CT mentions, news feed, trending topics |
| **Indicators** | RSI, MACD, EMA, Bollinger, volume profile, pattern detection |

All integrations implement `BaseIntegration` with health checks, connection lifecycle, and graceful degradation via `safe_call()`.

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run specific test modules
python -m pytest tests/test_agents.py -v
python -m pytest tests/test_credits.py -v
python -m pytest tests/test_widgets.py -v
```

Test coverage includes:
- Agent persona creation and trade plan generation
- Auto-config generation from onboarding inputs
- Credit economy (spending, access control, tiers)
- Integration module interfaces
- Library package exports
- Position tracking and evaluation
- Context snapshot building
- Template matching (keyword + regex patterns)
- V7.0 dashboard widget rendering

## Development

### Code Style

- **Linter:** Ruff with `line-length = 100`, targeting Python 3.11
- **Rules:** `E` (errors), `F` (pyflakes), `I` (imports), `W` (warnings)
- **Tests:** pytest with `asyncio_mode = "auto"`

```bash
# Lint
ruff check .

# Format
ruff format .
```

### Key Design Principles

- **Chat = Control Plane** — The chat layer handles analysis, planning, confirmation, and monitoring. It never executes trades directly.
- **Financial Layer = Execution** — All order placement, modification, and cancellation goes through the financial layer API.
- **MCP = Context Bus** — A single orchestrator aggregates data from all providers, feeding agents a unified snapshot.
- **Persona-Based Agents** — Each agent persona has specialized rules, horizons, and risk parameters tuned to a trading style.
- **Stub-First Development** — All external services have demo/stub implementations, enabling full functionality without infrastructure.
