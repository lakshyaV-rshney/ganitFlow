#!/usr/bin/env bash
set -euo pipefail

# ganitFlow v1.2.1 â€” Cross-Distro Linux Installer & Launcher
# Author: Lakshya Varshney | https://ganitflow.vercel.app
# License: MIT

VERSION="1.2.1"
REPO_URL="https://github.com/lakshyaV-rshney/ganitFlow"
ZIP_URL="https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip"
INSTALL_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ganitFlow"
BIN_DIR="$HOME/.local/bin"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
MODE="${1:-}"

say()  { printf "\033[1;36m[ganitFlow]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[warn]\033[0m %s\n" "$*"; }
die()  { printf "\033[1;31m[error]\033[0m %s\n" "$*" >&2; exit 1; }

uninstall_ganitflow() {
  say "Removing ganitFlow from $INSTALL_DIR..."
  pkill -f "uvicorn app.main:app" 2>/dev/null || true
  rm -rf "$INSTALL_DIR"
  rm -f "$BIN_DIR/ganitflow" "$APP_DIR/ganitFlow.desktop"
  say "ganitFlow uninstalled cleanly."
  exit 0
}

launch_studio() {
  [ -d "$INSTALL_DIR/.venv" ] || die "ganitFlow is not installed in $INSTALL_DIR. Run without --launch first."
  cd "$INSTALL_DIR"
  if command -v ollama >/dev/null 2>&1 && [ "$(cat "$INSTALL_DIR/.edition" 2>/dev/null || echo full)" != "cloud" ]; then
    pgrep -x ollama >/dev/null 2>&1 || nohup ollama serve >/dev/null 2>&1 &
  fi
  if ! curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    say "Starting ganitFlow Studio on http://127.0.0.1:8000..."
    nohup "$INSTALL_DIR/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000 >/tmp/ganitflow.log 2>&1 &
    for _ in $(seq 1 30); do
      curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1 && break
      sleep 1
    done
  fi
  if command -v google-chrome >/dev/null 2>&1; then
    nohup google-chrome --app="http://127.0.0.1:8000" >/dev/null 2>&1 &
  elif command -v chromium >/dev/null 2>&1; then
    nohup chromium --app="http://127.0.0.1:8000" >/dev/null 2>&1 &
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://127.0.0.1:8000" >/dev/null 2>&1 &
  else
    say "Open http://127.0.0.1:8000 in your browser."
  fi
}

case "$MODE" in
  --uninstall) uninstall_ganitflow ;;
  --launch)    launch_studio; exit 0 ;;
  --full)      EDITION="full" ;;
  --offline)   EDITION="offline" ;;
  --cloud)     EDITION="cloud" ;;
  "")
    if [ -t 0 ]; then
      echo ""
      echo "  ganitFlow v$VERSION â€” Linux Setup"
      echo "  1) Full Studio   (HF + Local Ollama + Gemini + Edge-TTS) [Recommended]"
      echo "  2) 100% Offline  (Local Ollama + Edge-TTS only)"
      echo "  3) Cloud Lite    (HF + Gemini only, zero GPU/Ollama)"
      echo "  4) Uninstall     (Remove ganitFlow)"
      printf "  Choose [1-4] (default 1): "
      read -r choice
      case "${choice:-1}" in
        1) EDITION="full" ;;
        2) EDITION="offline" ;;
        3) EDITION="cloud" ;;
        4) uninstall_ganitflow ;;
        *) die "Invalid choice." ;;
      esac
    else
      EDITION="full"
    fi
    ;;
  *)
    echo "Usage: $0 [--full | --offline | --cloud | --launch | --uninstall]"
    exit 1
    ;;
esac

command -v curl >/dev/null 2>&1 || die "curl is required."
command -v unzip >/dev/null 2>&1 || command -v git >/dev/null 2>&1 || die "git or unzip is required."

if ! command -v uv >/dev/null 2>&1; then
  say "Installing uv package manager..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  warn "ffmpeg not found in PATH (imageio-ffmpeg wheel will be used; system ffmpeg recommended)."
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APP_DIR"

if [ ! -d "$INSTALL_DIR/app" ]; then
  say "Downloading ganitFlow source..."
  if command -v git >/dev/null 2>&1; then
    git clone --depth 1 "$REPO_URL.git" "$INSTALL_DIR"
  else
    tmpzip="$(mktemp /tmp/ganitflow.XXXXXX.zip)"
    curl -fsSL "$ZIP_URL" -o "$tmpzip"
    unzip -q "$tmpzip" -d /tmp/ganitflow_extract
    cp -r /tmp/ganitflow_extract/ganitFlow-main/* "$INSTALL_DIR/"
    rm -rf "$tmpzip" /tmp/ganitflow_extract
  fi
fi

cd "$INSTALL_DIR"
echo "$EDITION" > "$INSTALL_DIR/.edition"
[ -f "$INSTALL_DIR/.env" ] || [ ! -f "$INSTALL_DIR/.env.example" ] || cp "$INSTALL_DIR/.env.example" "$INSTALL_DIR/.env"

say "Creating Python 3.13 environment and installing dependencies..."
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt

if [ "$EDITION" != "cloud" ]; then
  if ! command -v ollama >/dev/null 2>&1; then
    say "Installing Ollama for local inference..."
    curl -fsSL https://ollama.com/install.sh | sh
  fi
  pgrep -x ollama >/dev/null 2>&1 || nohup ollama serve >/dev/null 2>&1 &
  sleep 2
  say "Pulling qwen2.5-coder:3b..."
  ollama pull qwen2.5-coder:3b || warn "Could not pull qwen2.5-coder:3b automatically; run 'ollama pull qwen2.5-coder:3b' later."
fi

cat > "$BIN_DIR/ganitflow" <<EOF
#!/usr/bin/env bash
exec bash "$INSTALL_DIR/launcher/linux/ganitFlow-linux.sh" --launch
EOF
chmod +x "$BIN_DIR/ganitflow" "$INSTALL_DIR/launcher/linux/ganitFlow-linux.sh"

cat > "$APP_DIR/ganitFlow.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ganitFlow
Comment=Verified Manim STEM Explainer Studio
Exec=$BIN_DIR/ganitflow
Icon=$INSTALL_DIR/app/static/favicon.svg
Terminal=false
Categories=Education;Science;
EOF

say "Installed ($EDITION edition). Launching ganitFlow Studio..."
launch_studio
