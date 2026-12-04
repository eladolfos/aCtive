# Shared by the aCtive commands in bin/ (sourced, not run). Sets ACTIVE_ROOT (the agent folder)
# and PY (python3 of the conda environment cteq-active when it exists, else python3 on PATH).
_self="${BASH_SOURCE[1]}"
while [ -L "$_self" ]; do
  _link=$(readlink "$_self"); case "$_link" in /*) _self="$_link" ;; *) _self="$(dirname "$_self")/$_link" ;; esac
done
ACTIVE_ROOT="${ACTIVE_ROOT:-$(cd "$(dirname "$_self")/.." && pwd)}"
export ACTIVE_ROOT
active_env_python() {
  if [ "${CONDA_DEFAULT_ENV:-}" = "cteq-active" ] && command -v python3 > /dev/null; then
    PY=python3; return
  fi
  local prefix
  prefix=$(python3 "$ACTIVE_ROOT/tools/check_env.py" --prefix 2> /dev/null) || true
  if [ -n "$prefix" ] && [ -x "$prefix/bin/python" ]; then PY="$prefix/bin/python"; else PY=python3; fi
}
PY=python3
