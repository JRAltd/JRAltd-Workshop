# AegisShield — Unified AI & Network Active Defense

A **100% local, zero-cloud-credit ($0 runtime cost)** Windows 10/11 active-defense security suite with a live local Web Dashboard (`http://127.0.0.1:5180`), Windows system-tray notifications, decoy honeypots & slow-drip AI tarpits, phishing/redirect forensics, and a localhost AI prompt/secret firewall proxy (`http://127.0.0.1:5181`).

Built by **JRAltd Inc.** (`net8.0-windows` ASP.NET Core Kestrel + Windows Forms tray host, zero third-party NuGet dependencies).

## Core Modules

1. **Active Decoy Honeypots & Slow-Drip AI Tarpit**
   - Arms decoy canary endpoints simulating high-value targets (`:11435` Fake Ollama LLM API, `:18000` Fake OpenAI/vLLM Server, `:18080` Fake `.env` Web Trap, `:2222` Fake SSH Pre-Banner Tarpit, plus custom ports).
   - **Slow-Drip AI Tarpit:** Holds automated scanner sockets open and drips synthetic bytes every ~1.8s to burn bot timeouts and compute budgets while logging probe headers/payloads.
   - **Automated Windows Firewall Blocking:** Instantly blocks unauthorized scanner IPs inbound & outbound when running as Administrator (with automatic loopback, NIC, default gateway, DNS, and private LAN safety guards).

2. **Host Process-to-Socket Watchdog & Firewall Manager**
   - Low-overhead Windows IP Helper (`iphlpapi.dll`) TCP socket monitor mapping ports to owning PIDs.
   - Flags `0.0.0.0`-exposed local AI/admin services (Ollama, LM Studio, ComfyUI, Gradio, Jupyter, Ray, Qdrant, Docker, RDP, SMB) with **1-Click Lock to Localhost**.
   - Cross-checks outbound traffic against **Abuse.ch Feodo C2** and **Emerging Threats** IP feeds, reverse-tunnel binaries (`ngrok`, `cloudflared`, `frpc`, `chisel`), high-fanout scanning spikes, and robotic periodic C2 heartbeats.
   - Includes **1-Click Emergency Clear Firewall** in the UI, system tray, and standalone `.bat`.

3. **Local Phishing, Redirect & AI Scam Forensics**
   - SSRF-safe HTTP `3xx` redirect unroller revealing masked destination URLs without executing scripts.
   - Detects IDN/Punycode homographs, brand typosquatting, deceptive display-link mismatches, hidden Unicode BiDi/zero-width characters, live **RDAP domain registration age**, DNS `MX`/`SPF`, and TLS certificates.

4. **Local AI App & Agent Guardrail Proxy (`http://127.0.0.1:5181`)**
   - Transparent localhost guardrail proxy for OpenAI / Ollama / Gemini compatible apps.
   - Blocks direct & indirect prompt injections, Base64-obfuscated overrides, and invisible Plane-14 Unicode tag smuggling (`U+E0000`).
   - Automatically redacts (or blocks) leaked API keys (`sk-...`, `AIza...`, `AKIA...`, `ghp_...`), PEM private keys, JWTs, SSNs, and Luhn-verified payment cards, while enforcing request/token circuit breakers against runaway spend.

## Building from Source

```powershell
# Run or build Release binary
dotnet build -c Release

# Build complete self-contained win-x64 Inno Setup 6 installer (dist\AegisShield-Setup.exe)
.\Build Installer.bat
```
