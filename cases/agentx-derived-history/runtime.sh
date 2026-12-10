cached="${XDG_CACHE_HOME:-$HOME/.cache}/inferencex-replay/bun-1.4.4"
if [[ -x "$cached/bun" ]]; then export PATH="$cached:$PATH"; fi
export PYTHONDONTWRITEBYTECODE=1
