#!/bin/sh
# Installs volleyball-stats, then starts it; run again, it brings the code up to date (a broken install repaired), then
# starts it.
#
#   curl -LsSf https://raw.githubusercontent.com/josselinbuils/volleyball-stats/main/install.sh | sh
#
# macOS, Ubuntu or Debian (apt), or Windows' Ubuntu (WSL2): uv (its own installer), the code from GitHub's archive (no git: updates.py,
# the app then updating it by itself), the libraries, ffmpeg and the models (Diagnostics' download); on Linux and WSL2
# curl through apt, and ffmpeg on ARM. Run from a developer's git checkout (`./install.sh` in it), it keeps that checkout. The
# .dmg's app runs it so (packaging/macos). Then the launcher, and the app, which makes its shortcut (shortcut.py).
set -e

RAW=https://raw.githubusercontent.com/josselinbuils/volleyball-stats/main
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in fr*) FR=1 ;; *) FR= ;; esac
[ "$(uname -s)" = Darwin ] && defaults read -g AppleLanguages 2>/dev/null | sed -n 2p | grep -q '"fr' && FR=1
# say FRENCH ENGLISH, or say ENGLISH
say() { if [ -n "$FR" ] || [ -z "$2" ]; then printf '\n\033[1m%s\033[0m\n' "$1"; else printf '\n\033[1m%s\033[0m\n' "$2"; fi; }
# set -e stops with the failed command's own words only.
failed() {
  status=$?
  [ "$status" -eq 0 ] || say "L'installation a échoué : relancez-la une fois réglé ce qui est dit au-dessus." \
    "The installation failed: run it again once what is said above is fixed."
}
trap failed EXIT

launcher=$HOME/.local/bin/volleyball-stats
# Run from a copy of the code, that copy; else the install its launcher names, unless its disk is gone; else
# ~/volleyball-stats.
here=$(cd "$(dirname "$0")" 2>/dev/null && pwd || true)
if [ -n "$here" ] && [ -f "$here/pyproject.toml" ] && grep -q 'name = "volleyball-stats"' "$here/pyproject.toml"; then
  DIR=$here
else
  named=$(sed -n 's/^cd "\(.*\)" && exec .*/\1/p' "$launcher" 2>/dev/null || true)
  [ -n "$named" ] && [ -d "$(dirname "$named")" ] || named=$HOME/volleyball-stats
  DIR=${VOLLEYBALL_STATS_DIR:-$named}
fi
export PATH="$HOME/.local/bin:$PATH"

# Its code and libraries are not replaced under an analysis or an import (`jobs`); an install too broken to tell is repaired.
if [ -x "$DIR/.venv/bin/python" ]; then
  running=$(cd "$DIR" && .venv/bin/python -c 'from pathlib import Path; from volleyball_stats import jobs; print(any(j["running"] for j in jobs.state(Path("outputs"))))' 2>/dev/null || true)
  if [ "$running" = True ]; then
    say "Volleyball Stats travaille encore (analyse ou import) : attendez sa fin, ou arrêtez-le dans l'application." \
      "Volleyball Stats is still working (an analysis or an import): wait for its end, or stop it in the app."
    exit 1
  fi
fi

# Linux and WSL2: curl through apt, and ffmpeg on ARM (the app brings its own elsewhere: tools.py).
if [ "$(uname -s)" != Darwin ]; then
  missing=""
  needed=curl
  [ "$(uname -m)" = x86_64 ] || needed="ffmpeg curl"
  for tool in $needed; do
    command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"
  done
  if [ -n "$missing" ]; then
    say "Installation de$missing : votre mot de passe est demandé (rien ne s'affiche en le tapant)." \
      "Installing$missing: it asks for your password (typing shows nothing)."
    sudo apt-get update </dev/tty
    # shellcheck disable=SC2086
    sudo apt-get install -y $missing </dev/tty
  fi
fi
if ! command -v uv >/dev/null 2>&1; then
  say "Installation de uv…" "Installing uv…"
  # Downloaded first: a cut download stops here (piped, `sh` would run what came and hide it).
  work=$(mktemp -d)
  curl -LsSf https://astral.sh/uv/install.sh -o "$work/uv-install.sh"
  sh "$work/uv-install.sh"
  rm -rf "$work"
  command -v uv >/dev/null 2>&1 || { say "uv n'a pas pu être installé." "uv could not be installed."; exit 1; }
  # Brought here: `stats uninstall` removes it too, with its cache and Pythons (app.UV_OURS).
  mkdir -p "$HOME/.local/share/volleyball-stats" && : >"$HOME/.local/share/volleyball-stats/uv-installed"
fi
# A developer's git checkout stays one (its owner pulls); else GitHub's archive, which the app updates by itself.
if [ ! -e "$DIR/.git" ]; then
  say "Téléchargement de volleyball-stats…" "Downloading volleyball-stats…"
  work=$(mktemp -d)
  curl -fsSL "$RAW/src/volleyball_stats/updates.py" -o "$work/updates.py"
  (cd "$work" && uv run --no-project --python 3.12 -- python -I "$work/updates.py" install "$DIR")
  rm -rf "$work"
fi
cd "$DIR"
say "Installation des bibliothèques : la première fois, de longues minutes…" "Installing the libraries: the first time, many minutes…"
uv sync
say "Téléchargement de ffmpeg et des modèles…" "Downloading ffmpeg and the models…"
uv run python -m volleyball_stats.doctor --models
UV=$(command -v uv)

# The launcher, with the PATH this script found the tools on (a shortcut opens with the system's default one, which
# lacks ~/.local/bin, and Homebrew's /opt/homebrew/bin on Apple chips). The app makes its shortcut on it at start (shortcut.py).
mkdir -p "$HOME/.local/bin"
printf '#!/bin/sh\nexport PATH="%s:$PATH"\ncd "%s" && exec "%s" run stats "$@"\n' "$PATH" "$DIR" "$UV" >"$launcher"
chmod +x "$launcher"
if [ -n "$VOLLEYBALL_STATS_APP" ]; then
  # The .dmg's app, opened again: the app, apart from this window.
  say "Ouverture de Volleyball Stats : vous pouvez fermer cette fenêtre." "Opening Volleyball Stats: you can close this window."
  open "$VOLLEYBALL_STATS_APP"
  exit 0
fi
if [ "$(uname -s)" = Darwin ]; then
  say "Démarrage de volleyball-stats : quelques minutes la première fois. Ensuite, ouvrez « Volleyball Stats » dans Applications." \
    "Starting volleyball-stats: the first start takes a few minutes. Next time, open \"Volleyball Stats\" in Applications."
elif [ -n "$WSL_DISTRO_NAME" ]; then
  say "Démarrage de volleyball-stats : quelques minutes la première fois. Ensuite, ouvrez « Volleyball Stats » sur le bureau." \
    "Starting volleyball-stats: the first start takes a few minutes. Next time, open \"Volleyball Stats\" on the desktop."
else
  say "Démarrage de volleyball-stats : quelques minutes la première fois. Ensuite, ouvrez « Volleyball Stats » dans le menu des applications." \
    "Starting volleyball-stats: the first start takes a few minutes. Next time, open \"Volleyball Stats\" in the applications menu."
fi
exec "$UV" run stats
