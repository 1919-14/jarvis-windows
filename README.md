<div align="center">

# J.A.R.V.I.S. for Windows

**A local-first AI desktop assistant that talks, sees, remembers, and actually operates your PC.**

Built with **Tauri 2 + React** for the HUD and a **Python** backend over a single local WebSocket.
Bring your own model key — including any **OpenAI-compatible provider** such as TokenRouter.

[![CI](https://github.com/1919-14/jarvis-windows/actions/workflows/ci.yml/badge.svg)](https://github.com/1919-14/jarvis-windows/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/1919-14/jarvis-windows?display_name=tag)](https://github.com/1919-14/jarvis-windows/releases/latest)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0b6bcb?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-1f883d)

<img src="docs/hud.png" alt="JARVIS home screen: system, power and agenda cards on the left, the aurora character in the centre, weather and network on the right" width="100%" />

<sub>Demo data shown. Screenshots are generated with Playwright via <code>scripts/capture_screenshots.py</code>.</sub>

</div>

---

## What it does

JARVIS is more than a chat box on your desktop. Speak or type a request, and it can:

- **Answer out loud** with a local wake word (“Hey Jarvis”), push-to-talk (**Ctrl+Space**), and a calm floating aurora character that opens its mouth while replying.
- **Route across model providers** — Gemini, Groq, OpenRouter, NVIDIA NIM, Mistral, Claude, OpenAI, xAI, Meta Llama or your own OpenAI-compatible endpoint — with smart per-request routing and automatic fallback.
- **Drive a browser** through your signed-in Chrome via the bundled extension, or a Playwright Chromium owned by JARVIS.
- **Operate desktop apps** with UI Automation behind an explicit, time-limited consent banner.
- **Pair your phone** over Tailscale with signed messages, a QR + PIN handshake, and optional WebRTC screen streaming.
- **Use WhatsApp as a remote** by linking JARVIS as a companion device.
- **Remember** facts, routines and playbooks; a nightly digest turns the day's conversations into a short journal note.
- **Connect tools** through MCP servers, Gmail (read + drafts only), GitHub, Notion, Google Calendar, Todoist, Home Assistant, Brave Search, Zapier and more.
- **Control an Android TV** over network ADB — launch, pause, volume, power, and cast what you are watching.
- **Stay hands-free** with camera gestures (read, steps, music, presentations, timers and custom poses).

| | |
|---|---|
| 🎙️ **Voice** | Local openWakeWord detection, Groq Whisper transcription, Piper offline TTS, plus ElevenLabs / Google Chirp cloud voices and optional Gemini Live voice mode. |
| 🧠 **Models** | Multi-provider key vault, model discovery, benchmark-based auto routing, quota-aware fallback ladder, offline Ollama mode, custom OpenAI-compatible providers. |
| 💭 **Reasoning models** | DeepSeek / thinking models stream their chain of thought into a collapsible **Reasoning** panel in chat — never spoken aloud. Custom providers get a reasoning-effort selector (Off / Low / Medium / High, default **High** for DeepSeek). |
| 🖥️ **Automation** | Browser autopilot, desktop control with consent gate, screenshots, recording, file actions, power/volume control, Android TV. |
| 📱 **Companion** | Paired phone tasks, shared memory between phone and PC, read-only PC tools on the phone, file/link hand-off both ways. |
| 💬 **Channels** | HUD, voice, WhatsApp, paired phone — all routed through the same local pipeline. |
| 🔒 **Privacy** | Keys live in `%APPDATA%\Jarvis\secrets.json`; memory, chats and files stay on your disk. No account or relay service in the middle. |

## Screenshots

| Aurora character (speaking) | Chat overlay + collapsible reasoning |
|---|---|
| <img src="docs/orb-speaking.png" alt="Aurora character with animated speaking mouth" width="230" /> | <img src="docs/thinking.png" alt="Conversation with expanded reasoning panel" width="520" /> |

**Settings → API Keys → Custom provider** (base URL, model, reasoning effort, API key)

![Custom OpenAI-compatible provider card](docs/custom-provider.png)

## Download & install

Grab the latest Windows installer from the **[Releases page](https://github.com/1919-14/jarvis-windows/releases/latest)**.

- The installer bundles the Python backend, Chromium and the Piper voice. **No Python installation is required.**
- Wake-word detection and speech output run locally. Online transcription uses your Groq key; full-duplex live voice uses Gemini.
- On first launch you can choose **Explore without an AI key** for local features, or paste a key. Providers with free tiers: [Groq](https://console.groq.com/keys) and [Google AI Studio](https://aistudio.google.com/apikey).
- Builds are not code-signed yet, so Windows SmartScreen may show a warning: **More info → Run anyway**.

### Supported providers

Open **Settings → API Keys** to add any of these keys:

| Provider | Key type | Notes |
|---|---|---|
| Groq | Free tier | Fast cloud fallback; also powers Whisper transcription |
| Google Gemini | Free tier | Also supports Vertex AI via `gcloud auth application-default login` |
| OpenRouter | Free tier | Limited to `:free` models so routing never spends credits |
| NVIDIA NIM / Mistral | Free tier | OpenAI-compatible catalogs |
| OpenAI / Anthropic / xAI / Meta | Paid | Selectable models; not enabled by env vars automatically |
| **Custom provider** | Any | Base URL + model name + API key for any OpenAI-compatible `/chat/completions` endpoint |

#### Using a custom provider (TokenRouter, LM Studio, vLLM…)

1. Open **Settings → API Keys**.
2. In **Custom provider (OpenAI-compatible)** pick a preset (for example **TokenRouter**, base URL `https://api.tokenrouter.com/v1`) or enter your own base URL.
3. Enter the exact model id (for example `deepseek/deepseek-v4.1-flash-1214-free`) and your API key.
4. Choose a **Reasoning effort** — `Off`, `Low`, `Medium` or `High`. DeepSeek models default to **High**; plain chat models default to off.
5. Press **Save changes**. JARVIS stores the base URL, model and reasoning effort in `config.json`, stores the key in `secrets.json`, discovers the model, and selects it as the active model.

Requests are sent to:

```
POST {base_url}/chat/completions
Authorization: Bearer {api_key}
Content-Type: application/json
```

Reasoning output is captured separately from the answer, streamed into a collapsible **Reasoning** panel in the chat (auto-opens while thinking, collapses when the answer starts, click to reopen), and is **never sent to text-to-speech**. Inline reasoning tags are stripped from the spoken and displayed answer, and DeepSeek/OpenRouter `reasoning_content` fields are handled natively.

## Architecture

```
  Phone (Android)                         Windows desktop
  ───────────────                         ─────────────────────────────────────────
  signed envelopes  ──── Tailscale ────▶  React HUD (Tauri 2)
  optional WebRTC   ◀─── (100.64/10)      │  ws://127.0.0.1:8765
                                          ▼
  WhatsApp ◀── companion device ──  Python backend (jarvis-studio-backend)
                                    ├─ voice: openWakeWord → Groq STT → TTS
                                    ├─ llm/: router, providers, quota, ranking
                                    ├─ autopilot.py + actions/ (browser, desktop, TV, files)
                                    ├─ memory, routines, skills, heartbeat, digest
                                    └─ server/: WebSocket + WebRTC + pairing
```

| Path | What lives there |
|---|---|
| `jarvis-studio-gui/` | Tauri 2 + React HUD: home screen, aurora character, panels, settings, floating overlay, browser panel |
| `jarvis-studio-backend/` | Python backend: `main.py` orchestration, `llm/` providers and routing, `actions/`, `server/`, `autonomy/`, `transcription/`, `tts/`, `wake_word/` |
| `contracts/` | Shared JSON contracts for phone ↔ PC |
| `scripts/` | Release build, backend freezing, Playwright verification and screenshot capture |
| `docs/` | Screenshots and design/verification notes |
| `start.py` | Launch backend + GUI for local development |

## Run from source

Requirements: **Windows 10/11**, **Python 3.11+**, **Node.js 20+**, **Rust toolchain** (stable, with MSVC Build Tools), WebView2 runtime.

```powershell
git clone https://github.com/1919-14/jarvis-windows.git
cd jarvis-windows

# Backend
cd jarvis-studio-backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cd ..

# GUI
cd jarvis-studio-gui
npm ci
cd ..

# Launch both (desktop build; rebuilds once after UI/native changes)
python start.py

# Development with Vite/Tauri hot reload
python start.py --dev
```

Typed mode without the microphone:

```powershell
python jarvis-studio-backend\main.py --text
```

Optional packages fail soft: if one is missing, only its feature turns off and JARVIS says what to `pip install`.

<details>
<summary>Which package powers which feature</summary>

| Feature | Package(s) |
|---|---|
| Vertex AI (Gemini / Imagen / Chirp / Vision) | `google-auth` + `gcloud auth application-default login` |
| Browser autopilot | `playwright` + `playwright install chromium` |
| Camera OCR | Cloud Vision via Vertex, or local `easyocr` + `opencv-python` + `pillow` |
| HUD telemetry | `psutil` (GPU: `nvidia-ml-py` or `GPUtil`) |
| Volume control | `pycaw`, `comtypes` |
| Screenshots / QR codes | `mss` / `pillow` / `qrcode` |
| PDFs | `pypdf` (read), `fpdf2` (write) |
| Video recording | `opencv-python` |
| Speed test | `speedtest-cli` |
| Phone pairing | `cryptography`, `rfc8785` + Tailscale |
| Live remote desktop | `aiortc` |
| WhatsApp | `neonize` |

</details>

## Build the Windows installer

```powershell
.\scripts\build.ps1
```

The script freezes the backend with PyInstaller, bundles Chromium and Piper assets, builds the Tauri frontend, and writes the NSIS installer to:

```
jarvis-studio-gui\src-tauri\target\release\bundle\nsis\JARVIS_<version>_x64-setup.exe
```

For a smaller installer that downloads runtime assets on first launch:

```powershell
.\scripts\package-backend.ps1 -Lean
```

## Releases & CI

- **CI** (`.github/workflows/ci.yml`) runs on every push and pull request to `main`: backend unit tests, frontend build/lint/typecheck/tests, and Rust `cargo check` + native tests.
- **Release** (`.github/workflows/release.yml`) builds the NSIS installer on `windows-latest` when you push a version tag. Both tag styles are accepted:

```powershell
git tag v0.4.0        # or: git tag app0.4.0 / app-0.4.0
git push origin v0.4.0
```

Before publishing, the workflow verifies the tag matches all three version fields:

- `jarvis-studio-gui/package.json`
- `jarvis-studio-gui/src-tauri/tauri.conf.json`
- `jarvis-studio-gui/src-tauri/Cargo.toml`

The installer is published as `JARVIS-v<version>-x64-setup.exe` on the GitHub Release. Run the workflow manually from **Actions → Release → Run workflow** for a dry run that uploads the installer as a workflow artifact without publishing.

## Development

```powershell
# Backend tests (no network or API keys required)
cd jarvis-studio-backend
python -m unittest discover -s . -p "test_*.py" -t .

# GUI checks
cd jarvis-studio-gui
npm run typecheck
npm run lint
npm test
npm run build
```

Regenerate the README screenshots (needs Playwright Chromium and a built GUI):

```powershell
cd jarvis-studio-gui; npm run build; cd ..
python -m playwright install chromium
python scripts\capture_screenshots.py
```

`scripts/capture_screenshots.py` runs a tiny in-process demo backend and a Vite preview server, so no API keys or real backend are needed.

## Configuration & data locations

| What | Where |
|---|---|
| API keys | `%APPDATA%\Jarvis\secrets.json` (or env vars such as `GROQ_API_KEY`, `GEMINI_API_KEY`, `CUSTOM_API_KEY`) |
| Settings, custom provider URL/model, theme | `%APPDATA%\Jarvis\config.json` |
| Memory, chats, journal, skills | your chosen storage folder (default `~/Jarvis`) |
| MCP servers | `%APPDATA%\Jarvis\mcp.json` or Settings → MCP Servers |

Nothing in this repository contains real credentials. Secrets are never committed and are never echoed back to the UI.

## Privacy & safety

- Wake-word detection runs on your PC. When online transcription is active, speech is sent to Groq Whisper with your key. Optional Gemini Live mode streams audio to Google.
- Text prompts, and camera frames when using OCR, go to the provider you configured.
- Browser and desktop automation require explicit approval; desktop control runs behind a time-limited consent banner with a stop control.
- Phone pairing uses signed envelopes over your own Tailscale network; no relay server is involved.
- See [SECURITY.md](SECURITY.md) for the vulnerability reporting process and hardening tips.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first. Please report security issues privately as described in [SECURITY.md](SECURITY.md).

## Credits & license

MIT — see [LICENSE](LICENSE).

- **Wake-word model:** bundled `hey_jarvis` model from [openWakeWord](https://github.com/dscripka/openWakeWord) by David Scripka. Code is Apache-2.0; the pre-trained model is **CC BY-NC-SA 4.0** (non-commercial). For commercial builds, train your own model and place it at `jarvis-studio-backend/wake_word/models/hey_jarvis.onnx` or set `JARVIS_WAKE_MODEL_PATH`.
- **Gesture model:** Google MediaPipe (Apache-2.0); see `jarvis-studio-gui/public/gesture-assets/GESTURE-MODEL-LICENSE.txt`.
- **Icons:** [Lucide](https://lucide.dev) (ISC).
- **WhatsApp bridge:** [neonize](https://github.com/krypton-byte/neonize)/whatsmeow (unofficial; see the README section on WhatsApp for risks).

*JARVIS and Iron Man are trademarks of Marvel. This is an unofficial fan project, not affiliated with or endorsed by Marvel or Disney.*
