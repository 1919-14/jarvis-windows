"""Capture README screenshots with Playwright against the real GUI build.

A tiny in-process WebSocket server speaks the JARVIS backend protocol with demo
data (no API keys, no network, no real backend needed), Vite serves the built HUD,
and Chromium takes the screenshots in ``docs/``.

Usage:
    python scripts/capture_screenshots.py
    python scripts/capture_screenshots.py --no-server   # reuse a running preview
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUI = ROOT / "jarvis-studio-gui"
PREVIEW_URL = "http://127.0.0.1:4173"

SCREEN = {
    "accent": "#00e5ff", "accent2": "#6fe9ff", "rgb": [0, 229, 255],
    "background": "grid", "image": "", "density": "normal",
    "font": "clean", "corners": 14, "glow": 40, "cards": "clean",
    "core": "orb", "gauges": "bars",
    "panels": {"system": True, "power": True, "agenda": True,
               "weather": True, "network": True, "terminal": True},
    "order": {"left": ["system", "power", "agenda"],
              "right": ["weather", "network", "terminal"]},
    "presets": [],
}

CUSTOM_MODEL = "deepseek/deepseek-v4.1-flash-1214-free"

SYSINFO = {
    "provider": "custom",
    "model": f"custom:{CUSTOM_MODEL}",
    "model_override": f"custom:{CUSTOM_MODEL}",
    "available_models": [
        {"label": "Auto", "opts": [{"value": "auto", "label": "Auto — pick the best model per request"}]},
        {"label": "Google Gemini (API key)", "opts": [
            {"value": "gemini-3.5-flash", "label": "Gemini 3.5 Flash"},
            {"value": "gemini-2.5-flash", "label": "Gemini 2.5 Flash"},
        ]},
        {"label": "Groq (cloud · fallback)", "opts": [
            {"value": "openai/gpt-oss-120b", "label": "openai/gpt-oss-120b"},
            {"value": "openai/gpt-oss-20b", "label": "openai/gpt-oss-20b"},
        ]},
        {"label": "Custom (api.tokenrouter.com)", "opts": [
            {"value": f"custom:{CUSTOM_MODEL}", "label": CUSTOM_MODEL},
        ]},
    ],
    "task_model_tiers": [], "tts": "piper", "wakeWord": "hey_jarvis",
    "ram": 16.0, "vram": None, "allowed_dirs": [],
    "has_groq_key": True, "groq_key_count": 1,
    "has_gemini_key": True, "gemini_key_count": 1,
    "has_nvidia_key": False, "nvidia_key_count": 0,
    "has_mistral_key": False, "mistral_key_count": 0,
    "has_openrouter_key": False, "openrouter_key_count": 0,
    "has_openai_key": False, "openai_key_count": 0,
    "has_anthropic_key": False, "anthropic_key_count": 0,
    "has_xai_key": False, "xai_key_count": 0,
    "has_meta_key": False, "meta_key_count": 0,
    "has_custom_key": True, "custom_key_count": 1,
    "custom_base_url": "https://api.tokenrouter.com/v1",
    "custom_model": CUSTOM_MODEL,
    "custom_reasoning_effort": "high",
    "routing": {"ranked": 0, "in_progress": False},
    "quota": {"benched": []},
    "vertex": False, "provider_mode": "gemini",
    "offline_model": "", "ollama_url": "http://localhost:11434",
    "has_elevenlabs_key": False, "has_google_maps_key": False, "has_tavily_key": False,
    "places_source": "osm", "storage_dir": "C:/Users/demo/Jarvis",
    "storage_configured": True, "needs_setup": False,
    "native_audio": False, "native_tools": True, "manual_location": None,
    "image_model": False, "always_on": False, "conversation_mode": False,
    "system_alerts": False, "heartbeat": {"enabled": False, "every_min": 30,
    "start": "08:00", "end": "22:00", "file": "", "has_items": False},
    "devices": {"open_handoffs": True, "accept_files": True},
    "digest": {"enabled": True}, "skills_count": 4,
    "stt": "groq", "stt_active": "groq", "screen": SCREEN,
    "overlay": {"enabled": True, "mode": "except", "apps": []},
    "autopilot_model": "", "autopilot_model_active": "auto",
    "autopilot_thinking": -1, "autopilot_vision": True,
    "agent_mode": False, "task_tier": "", "active_agent": "auto",
    "provider_label": "Custom",
}

TELEMETRY = {
    "cpu": 24, "ram": 47, "disk": 58, "diskActivity": 6, "gpu": 18, "net": 22,
    "down": 46.4, "up": 7.8, "ping": 16, "temp": 44,
    "batteryPct": 86, "charging": True, "remaining": "",
    "ramTotalGb": 16, "diskUsedGb": 512, "diskTotalGb": 1024,
    "gpuName": "NVIDIA GeForce RTX 4060",
}

WEATHER = {
    "temp": 27, "condition": "Partly cloudy", "location": "Mumbai, Maharashtra",
    "humidity": 64, "wind": "12 km/h", "aqi": 68,
    "hours": [
        {"t": "NOW", "c": 27, "i": "◔"}, {"t": "14", "c": 28, "i": "◔"},
        {"t": "15", "c": 29, "i": "○"}, {"t": "16", "c": 29, "i": "○"},
        {"t": "17", "c": 28, "i": "◔"}, {"t": "18", "c": 27, "i": "☁"},
    ],
}

SCHEDULE = [
    {"time": "09:30", "task": "Design review with the team", "now": True, "duration": "45m"},
    {"time": "13:00", "task": "Ship JARVIS v0.4.0", "done": False},
    {"time": "18:30", "task": "Evening run", "done": False},
]

NETINFO = {"localIp": "192.168.1.24", "publicIp": "203.0.113.42",
           "location": "Mumbai, Maharashtra, IN"}

DEMO_HISTORY = [
    {"role": "user", "text": "What's on my agenda today?"},
    {"role": "jarvis", "text": "You have three items today: a design review with the team at 9:30, "
     "the JARVIS v0.4.0 release at 13:00, and an evening run at 18:30.",
     "thinking": "The user wants today's agenda. There are three items: the 9:30 design review "
     "is marked as happening now, the v0.4.0 release is at 13:00, and the evening run is at 18:30. "
     "I'll list them in time order and keep the reply concise."},
]

COMMANDS = [
    {"type": "weather", "target": "Mumbai", "message": "27°C, partly cloudy", "ok": True, "ts": time.time() - 420},
    {"type": "app", "target": "Spotify", "message": "Opened · playing Focus playlist", "ok": True, "ts": time.time() - 240},
    {"type": "schedule", "target": "today", "message": "Added evening run at 18:30", "ok": True, "ts": time.time() - 90},
]


class DemoBackend:
    """Minimal WebSocket server that replays the events the HUD expects."""

    def __init__(self, port: int = 8765):
        self.port = port
        self.connections: set = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.thread: threading.Thread | None = None
        self.ready = threading.Event()
        self._stop: asyncio.Future | None = None

    def _events(self, history=False, status="idle") -> list[dict]:
        out = [
            {"event": "screen", "data": SCREEN},
            {"event": "config", "data": SYSINFO},
            {"event": "sysinfo", "data": SYSINFO},
            {"event": "telemetry", "data": TELEMETRY},
            {"event": "weather", "data": WEATHER},
            {"event": "schedule", "data": SCHEDULE},
            {"event": "netinfo", "data": NETINFO},
            {"event": "command_log", "data": COMMANDS},
            {"event": "status", "data": status},
        ]
        if history:
            out.append({"event": "history", "data": DEMO_HISTORY})
        return out

    async def _handler(self, ws):
        self.connections.add(ws)
        try:
            await ws.send(json.dumps({"event": "history", "data": []}))
            for ev in self._events():
                await ws.send(json.dumps(ev))
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if msg.get("type") == "refresh_models":
                    for ev in self._events():
                        await ws.send(json.dumps(ev))
        except Exception:
            pass
        finally:
            self.connections.discard(ws)

    async def _broadcast_async(self, events: list[dict]):
        dead = []
        for ws in list(self.connections):
            try:
                for ev in events:
                    await ws.send(json.dumps(ev))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.connections.discard(ws)

    def broadcast(self, events: list[dict]):
        if self.loop and self.loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(self._broadcast_async(events), self.loop)
            fut.result(timeout=5)

    def start(self):
        async def main():
            self.loop = asyncio.get_running_loop()
            import websockets

            async with websockets.serve(self._handler, "127.0.0.1", self.port):
                self.ready.set()
                await asyncio.Future()

        def runner():
            try:
                asyncio.run(main())
            except Exception as exc:  # noqa: BLE001
                print(f"[mock] server stopped: {exc}", file=sys.stderr)
                self.ready.set()

        self.thread = threading.Thread(target=runner, daemon=True)
        self.thread.start()
        self.ready.wait(5)


def start_preview():
    vite = GUI / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.exists():
        raise SystemExit("Run `npm install` in jarvis-studio-gui first (vite not found).")
    proc = subprocess.Popen(
        ["node", str(vite), "preview", "--port", "4173", "--strictPort", "--host", "127.0.0.1"],
        cwd=str(GUI), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(PREVIEW_URL, timeout=1) as resp:
                if resp.status == 200:
                    return proc
        except Exception:
            time.sleep(0.3)
    proc.terminate()
    raise SystemExit("Vite preview did not start on http://127.0.0.1:4173")


async def capture(out_dir: Path, with_server: bool):
    from playwright.async_api import async_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    backend = DemoBackend()
    backend.start()
    preview = start_preview() if with_server else None
    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            context = await browser.new_context(
                viewport={"width": 1440, "height": 900}, device_scale_factor=2,
                color_scheme="dark", reduced_motion="no-preference",
            )
            page = await context.new_page()
            page.on("pageerror", lambda err: print(f"[pageerror] {err}", file=sys.stderr))
            await page.goto(PREVIEW_URL, wait_until="networkidle")
            await page.wait_for_selector(".home", timeout=15000)
            await page.wait_for_selector(".orb", timeout=15000)
            await page.wait_for_function("document.fonts && document.fonts.status === 'loaded'")
            await page.wait_for_timeout(1400)

            # 1. Home screen — idle, clean starter chips, floating aurora character.
            await page.screenshot(path=str(out_dir / "hud.png"))
            print("saved docs/hud.png")

            # 2. Speaking state — hero reply + mouth animation + orb close-up.
            speaking = [{"event": "status", "data": "speaking"},
                        {"event": "history", "data": DEMO_HISTORY}]
            backend.broadcast(speaking)
            await page.wait_for_selector(".hero-reply", timeout=5000)
            await page.wait_for_timeout(650)
            await page.screenshot(path=str(out_dir / "hud-speaking.png"))
            print("saved docs/hud-speaking.png")
            orb = page.locator(".orb")
            await orb.screenshot(path=str(out_dir / "orb-speaking.png"))
            print("saved docs/orb-speaking.png")

            # 3. Conversation overlay with the demo exchange and collapsed reasoning panel.
            await page.locator('.home-nav-btn[title="Chat"]').click()
            await page.wait_for_selector(".chatov.open", timeout=5000)
            await page.wait_for_timeout(500)
            await page.screenshot(path=str(out_dir / "chat.png"))
            print("saved docs/chat.png")
            # Open the collapsible reasoning panel to show the streamed chain of thought.
            await page.locator(".cmsg-think-hd").first.click()
            await page.wait_for_timeout(300)
            await page.screenshot(path=str(out_dir / "thinking.png"))
            print("saved docs/thinking.png")
            await page.locator('button[aria-label="Close conversation"]').click()
            await page.wait_for_timeout(400)

            # 4. Settings ▸ API Keys with the custom provider card (TokenRouter demo).
            await page.locator('button[aria-label="Settings"]').click()
            await page.wait_for_selector(".settings-panel.sx", timeout=5000)
            await page.locator(".sx-link", has_text="API Keys").click()
            await page.wait_for_selector(".kc--custom", timeout=5000)
            await page.wait_for_timeout(500)
            await page.screenshot(path=str(out_dir / "settings-keys.png"))
            print("saved docs/settings-keys.png")
            await page.locator(".kc--custom").screenshot(path=str(out_dir / "custom-provider.png"))
            print("saved docs/custom-provider.png")

            await browser.close()
    finally:
        if preview is not None:
            preview.terminate()
            try:
                preview.wait(timeout=5)
            except Exception:
                preview.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "docs"))
    parser.add_argument("--no-server", action="store_true",
                        help="Reuse a running preview on :4173 instead of starting one.")
    args = parser.parse_args()
    asyncio.run(capture(Path(args.out), with_server=not args.no_server))


if __name__ == "__main__":
    main()
