# Personal AI Operating System — Full Stack Visual Plan

## 1. System Overview (Top-Down)

```
┌─────────────────────────────────────────────┐
│                YOU (Authority)              │
│  Final approval • Goal setting • Overrides  │
└─────────────────────────┬───────────────────┘
                          │
                Conversational Control Layer
                          │
┌─────────────────────────▼───────────────────┐
│        AI RECEPTIONIST / MANAGER CORE        │
│  • Asks for missing data                     │
│  • Summarizes options                        │
│  • Enforces system rules                     │
│  • Executes only with approval               │
└─────────────────────────┬───────────────────┘
                          │
        ┌─────────────────┼─────────────────┐
        │                 │                 │
┌───────▼───────┐ ┌───────▼───────┐ ┌────────▼────────┐
│  Memory Layer │ │ Decision Core │ │ Automation Layer │
│ (Life Graph)  │ │ (Reasoning)   │ │ (Scripts/Tasks)  │
└───────┬───────┘ └───────┬───────┘ └────────┬────────┘
        │                 │                 │
┌───────▼─────────────────▼─────────────────▼────────┐
│                 Data & Storage Layer                  │
│  Markdown • CSV • SQLite • Logs • Media references    │
└───────┬──────────────────────────────────────────────┘
        │
┌───────▼──────────────────────────────────────────────┐
│           Hardware & Sensor Layer (Local)             │
│  PCs • Server • NAS • Watch • Camera Glasses          │
└──────────────────────────────────────────────────────┘
```

---

## 2. Core Philosophy (Embedded in Every Layer)

- **Local-first** (no dependency on cloud survival)
- **Human-in-the-loop always**
- **Explainable decisions only**
- **Optimization priority:** Profit → Dominance → Stability → Expansion
- **Primary risk:** Loss of control (explicitly guarded against)

---

## 3. Data Foundation (Life Graph)

### Core Entity Map

```
[PERSON: Joseph]
   │
   ├── makes ──► [DECISION]
   │                │
   │                ├── affects ──► [FINANCIAL_EVENT]
   │                ├── creates ──► [TASK]
   │                └── logged_in ─► [TIME_BLOCK]
   │
   ├── operates ─► [BUSINESS_ENTITY]
   │                ├── CLIENT
   │                ├── DEVICE
   │                └── SERVICE
   │
   └── exists_in ─► [ENVIRONMENT_EVENT]
                     (shop / home / transit)
```

This graph is **append-only**. No destructive edits after baseline.

---

## 4. Control & Rules Layer (Constitution)

```
SYSTEM RULES (Hard Constraints)
--------------------------------
1. AI never acts with low confidence
2. AI defers during energy crash windows
3. Financial innovation requires approval
4. Legal / firing / life-critical decisions blocked
5. Human override always wins
```

These rules sit **above models, tools, and automations**.

---

## 5. Decision Intelligence Flow (Primary AI Function)

```
Trigger → Context Gathered → Past Decisions Retrieved
        → Tradeoffs Summarized → Missing Info Requested
        → Joseph Approves / Modifies / Rejects
        → Execution or Logging
```

Outcome feeds back into **Decision History**, improving future cycles.

---

## 6. Hardware Inventory (Documented, Expandable)

### Current / Planned Hardware Nodes

```
[Primary Workstation]
 - Windows
 - Daily operations

[Secondary Workstation]
 - Windows
 - Testing / automation

[Local Server]
 - Dedicated AI workloads
 - Model inference

[NAS]
 - Long-term memory
 - Backups
 - Logs / media references

[Smart Watch]
 - Heart rate
 - Stress
 - Sleep
 - Energy inference

[Camera Glasses]
 - Event-based capture
 - Tagged moments only
```

Each hardware node = **data source or execution target**, never authority.

---

## 7. Software Stack (Conceptual, Not Installed Yet)

```
UI / Dashboards
   ↓
Decision & Control Logic
   ↓
LLMs (Local, Swappable)
   ↓
Embeddings / Retrieval
   ↓
Structured Data (SQLite, CSV, MD)
   ↓
Local Hardware
```

No single point of failure. Everything replaceable.

---

## 8. Visual Planning Usage

This document is intended to:
- Live in your HTML / documentation repo
- Act as onboarding for future contributors
- Serve as a sanity-check against scope creep
- Prevent loss of control during expansion

---

## 9. Next Visual Additions (Future)

- Sequence diagrams (decision → execution)
- Hardware topology map (network-level)
- Dashboard wireframes
- Automation approval flows

---

**Status:** FOUNDATION LOCKED — SAFE TO BUILD ON

