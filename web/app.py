import os
import sys
import asyncio
import random
import numpy as np
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List
from contextlib import asynccontextmanager

# Ensure we can import core, services, and optimizer modules
sys.path.append(str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from core.datamodels import ContextCard, CardType
from services.katib import KatibMemoryManager
from services.muezzin import MuezzinEngine
from optimizer.nocturne_core import EvolutionaryOptimizer

def seed_initial_data(memory_manager: KatibMemoryManager):
    now = datetime.now(timezone.utc)
    cards = [
        ContextCard(
            card_type=CardType.ERROR,
            tags=["#python", "#api"],
            content="ZeroDivisionError: division by zero in API route handler. Traceback: line 42 in router.py",
            utility_score=0.9,
            priority_weight=1.8,
            impact=0.6,
            created_at=now,
            last_used_at=now
        ),
        ContextCard(
            card_type=CardType.ERROR,
            tags=["#database", "#postgres"],
            content="ConnectionTimeoutError: Database connection lost. Pool exhausted under 1000 requests/sec limit.",
            utility_score=0.75,
            priority_weight=1.2,
            impact=0.8,
            created_at=now,
            last_used_at=now
        ),
        ContextCard(
            card_type=CardType.CONSTRAINT,
            tags=["#security", "#auth"],
            content="Do not store plain text passwords in debug logs or output responses. Enforce PBKDF2 verification.",
            utility_score=1.0,
            priority_weight=2.0,
            created_at=now,
            last_used_at=now
        ),
        ContextCard(
            card_type=CardType.KNOWLEDGE,
            tags=["#cache", "#redis"],
            content="Redis cache hit rate optimized by adding direct key TTL expiration policies in services/cache.py.",
            utility_score=0.6,
            priority_weight=0.9,
            created_at=now,
            last_used_at=now
        )
    ]
    for card in cards:
        memory_manager.add_card(card)

# Define globals for shared state with module-level defaults
katib = KatibMemoryManager()
muezzin_engine = MuezzinEngine(k_base=10, csa_multiplier=2.5, hca_multiplier=1.2)
optimizer = EvolutionaryOptimizer(C=np.eye(4), sigma=0.5)
manual_shield_override = False
state_lock = asyncio.Lock()

# Seed default module-level instance immediately so tests have data
seed_initial_data(katib)

async def background_simulation_loop():
    global katib, optimizer
    while True:
        try:
            await asyncio.sleep(2)
            async with state_lock:
                now = datetime.now(timezone.utc)
                # 1. Apply memory decay
                katib.apply_decay(now, decay_rate=0.05)

                # 2. 30% probability of simulating a random bug
                if random.random() < 0.30:
                    random_tags = random.choice([
                        ["#asyncio"],
                        ["#1c"],
                        ["#rust"],
                        ["#asyncio", "#rust"],
                        ["#1c", "#asyncio"]
                    ])
                    bug_msgs = [
                        "RuntimeError: Task attached to a different loop in Playwright client.",
                        "DatabaseConnectionError: Pool exhausted under 1000 req/sec limit.",
                        "MemoryLeak: Unclosed WebSockets connection channels detected.",
                        "SyntaxError: Invalid token sequence in dynamic 1C query compiler.",
                        "PanicError: Segment fault core dump in custom Rust FFI extension."
                    ]
                    bug_card = ContextCard(
                        card_type=CardType.ERROR,
                        tags=random_tags,
                        content=random.choice(bug_msgs),
                        utility_score=round(random.uniform(0.6, 1.0), 2),
                        priority_weight=round(random.uniform(1.2, 2.2), 2),
                        impact=round(random.uniform(0.5, 0.9), 2),
                        created_at=now,
                        last_used_at=now
                    )
                    katib.add_card(bug_card)

                    # Expand the covariance matrix and increase step size (system panic growth)
                    optimizer.C += np.eye(4) * 1.5
                    optimizer.sigma += 0.1
                else:
                    # 3. 70% probability: stabilize and shrink towards normal state
                    decay_factor = 0.8
                    optimizer.C = np.eye(4) + (optimizer.C - np.eye(4)) * decay_factor
                    optimizer.sigma = 0.5 + (optimizer.sigma - 0.5) * decay_factor
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"Error in background simulation loop: {e}", file=sys.stderr)

@asynccontextmanager
async def lifespan(app: FastAPI):
    global katib, muezzin_engine, optimizer, manual_shield_override
    # Startup: recreate instances for server execution context
    katib = KatibMemoryManager()
    muezzin_engine = MuezzinEngine(k_base=10, csa_multiplier=2.5, hca_multiplier=1.2)
    optimizer = EvolutionaryOptimizer(C=np.eye(4), sigma=0.5)
    manual_shield_override = False

    seed_initial_data(katib)

    # Launch background worker
    bg_task = asyncio.create_task(background_simulation_loop())

    yield

    # Shutdown
    bg_task.cancel()
    try:
        await bg_task
    except asyncio.CancelledError:
        pass

app = FastAPI(title="Nocturne Control Center", lifespan=lifespan)

# Locate templates directory
templates_dir = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

def get_current_metrics() -> Dict[str, Any]:
    global manual_shield_override, optimizer
    tr_c = float(optimizer.C.trace())

    if manual_shield_override:
        p_shield = 1.0
        shield_active = True
    else:
        res = optimizer.check_manifold_trigger(tau=1.0, T=0.1)
        p_shield = res["p_shield"]
        shield_active = res["shield_active"]

    return {
        "p_shield": p_shield,
        "shield_active": shield_active,
        "sigma": optimizer.sigma,
        "trace": tr_c
    }

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    async with state_lock:
        cards = katib.get_active_cards()
        metrics = get_current_metrics()

    if metrics["shield_active"]:
        glow_class = "glow-red animate-pulse"
        radial_color = "text-error"
        status_badge_color = "badge-error shadow-[0_0_15px_rgba(239,68,68,0.3)] bg-red-600 border-red-600 font-bold"
        status_text = "SHIELD ACTIVE"
    else:
        glow_class = "glow-primary"
        radial_color = "text-[#0075ff]"
        status_badge_color = "badge-primary shadow-[0_0_15px_rgba(99,102,241,0.2)] bg-blue-600 border-blue-600 font-bold"
        status_text = "STANDBY"

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "cards": cards,
            "muezzin": muezzin_engine,
            "emergency_override": manual_shield_override,
            "sigma": metrics["sigma"],
            "p_shield": metrics["p_shield"],
            "shield_active": metrics["shield_active"],
            "trace": metrics["trace"],
            "glow_class": glow_class,
            "radial_color": radial_color,
            "status_badge_color": status_badge_color,
            "status_text": status_text
        }
    )

@app.get("/api/nocturne/pulse", response_class=HTMLResponse)
async def get_pulse(request: Request):
    async with state_lock:
        metrics = get_current_metrics()

    if metrics["shield_active"]:
        glow_class = "glow-red animate-pulse"
        radial_color = "text-error"
        status_badge_color = "badge-error shadow-[0_0_15px_rgba(239,68,68,0.3)] bg-red-600 border-red-600 font-bold"
        status_text = "SHIELD ACTIVE"
    else:
        glow_class = "glow-primary"
        radial_color = "text-[#0075ff]"
        status_badge_color = "badge-primary shadow-[0_0_15px_rgba(99,102,241,0.2)] bg-blue-600 border-blue-600 font-bold"
        status_text = "STANDBY"

    return templates.TemplateResponse(
        request,
        "pulse_partial.html",
        {
            "glow_class": glow_class,
            "radial_color": radial_color,
            "status_badge_color": status_badge_color,
            "status_text": status_text,
            "p_shield": metrics["p_shield"],
            "sigma": metrics["sigma"],
            "trace": metrics["trace"],
            "shield_active": metrics["shield_active"]
        }
    )

@app.get("/api/nocturne/cards", response_class=HTMLResponse)
async def get_cards(request: Request):
    async with state_lock:
        cards = katib.get_active_cards()
    return templates.TemplateResponse(
        request,
        "cards_partial.html",
        {"cards": cards}
    )

@app.post("/api/nocturne/toggle-shield", response_class=HTMLResponse)
async def toggle_shield_endpoint():
    global manual_shield_override
    async with state_lock:
        manual_shield_override = not manual_shield_override
        checked_str = "checked" if manual_shield_override else ""

    return HTMLResponse(content=f"""
    <input type="checkbox" 
           class="toggle toggle-error toggle-lg border-[#e31a1a]/40 bg-[#e31a1a]/10 checked:bg-[#e31a1a] shadow-[0_0_10px_rgba(227,26,26,0.15)] cursor-pointer" 
           hx-post="/api/nocturne/toggle-shield" 
           hx-swap="outerHTML"
           {checked_str} />
    """)

@app.post("/api/nocturne/inject-error", response_class=HTMLResponse)
async def inject_error_endpoint():
    global katib, optimizer
    async with state_lock:
        now = datetime.now(timezone.utc)
        card = ContextCard(
            card_type=CardType.ERROR,
            tags=["#chaos", "#manual", "#panic"],
            content="CRITICAL SYSTEM FAILURE: Manual injection of chaos error. Manifold threat levels spiking.",
            utility_score=1.0,
            priority_weight=2.5,
            impact=1.0,
            created_at=now,
            last_used_at=now
        )
        katib.add_card(card)
        # Crank covariance matrix and sigma to max
        optimizer.C += np.eye(4) * 10.0
        optimizer.sigma = 3.0

    return HTMLResponse(content="<span class='text-xs font-mono text-error uppercase font-bold animate-pulse'>Chaos Injected!</span>")

# --- LEGACY COMPATIBILITY ENDPOINTS (FOR TEST SUITE) ---

@app.get("/api/metrics", response_class=HTMLResponse)
async def get_metrics_endpoint(request: Request):
    async with state_lock:
        metrics = get_current_metrics()

    if metrics["shield_active"]:
        radial_color = "text-error"
        status_badge_color = "badge-error shadow-[0_0_15px_rgba(239,68,68,0.3)] bg-red-600 border-red-600 font-bold"
        status_text = "SHIELD ACTIVE"
        glow_class = "glow-red animate-pulse"
        shield_banner = """
        <div class="alert alert-error animate-pulse shadow-lg font-bold flex justify-center text-lg border-2 border-red-500 rounded-xl py-3 tracking-widest font-mono text-[#e31a1a] bg-[#e31a1a]/10">
            🚨 SHIELD PROTOCOL FORCED 🚨
        </div>
        """
    else:
        radial_color = "text-primary"
        status_badge_color = "badge-primary shadow-[0_0_15px_rgba(99,102,241,0.2)] bg-blue-600 border-blue-600 font-bold"
        status_text = "STANDBY"
        glow_class = "glow-primary"
        shield_banner = ""

    html_content = f"""
    <div id="metric-data-bridge" class="hidden" data-p-shield="{metrics['p_shield']}" data-sigma="{metrics['sigma']}" data-trace="{metrics['trace']}" data-shield-active="{str(metrics['shield_active'])}"></div>
    <div class="flex flex-col items-center justify-center space-y-6">
        <div class="relative flex items-center justify-center rounded-full {glow_class}">
            <div class="radial-progress {radial_color} font-mono font-black text-5xl" style="--value:{int(metrics['p_shield'] * 100)}; --size:16rem; --thickness:1.6rem;" role="progressbar">
                {int(metrics['p_shield'] * 100)}%
            </div>
        </div>
        <div class="text-center">
            <span class="text-xs font-mono uppercase tracking-widest text-base-content/40 block mb-1">Status: Manifold Threat Level</span>
            <span class="badge {status_badge_color} badge-lg font-mono font-bold tracking-widest py-3 px-6 text-white border-0">
                {status_text}
            </span>
        </div>
        <div class="w-full glass-panel rounded-2xl p-5 text-xs font-mono space-y-2 border border-white/5 bg-[#111c44]/30 backdrop-blur-md">
            <div class="flex justify-between border-b border-white/5 pb-2">
                <span class="text-base-content/40 uppercase">Sigma Step:</span>
                <span class="text-secondary font-bold">{metrics['sigma']:.4f}</span>
            </div>
            <div class="flex justify-between border-b border-white/5 pb-2">
                <span class="text-base-content/40 uppercase">Covariance Trace</span>
                <span class="text-secondary font-bold">{metrics['trace']:.4f}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-base-content/40 uppercase">Manifold P_Shield</span>
                <span class="text-[#0075ff] font-bold">{metrics['p_shield']:.6f}</span>
            </div>
        </div>
        {shield_banner}
    </div>
    """
    return HTMLResponse(content=html_content)

@app.post("/api/toggle-shield", response_class=HTMLResponse)
async def toggle_shield_legacy():
    global manual_shield_override
    async with state_lock:
        manual_shield_override = not manual_shield_override
        checked_str = "checked" if manual_shield_override else ""

    return HTMLResponse(content=f"""
    <input type="checkbox" class="toggle toggle-error toggle-lg" hx-post="/api/toggle-shield" hx-swap="outerHTML" {checked_str} />
    """)
