#!/usr/bin/env bash
# The packaged Strata: the Terminal, the engine and the model, all from the Nix store.
#
#   strata                     start the server with the pinned model (127.0.0.1:8080)
#   strata serve --port 8090   the same server on another port
#   strata serve --config ...  the server with a run config of your own
#
# The run config lives in the store, so it is copied into the state folder first: the engine's log and its
# working folder have to be writable, and the store is not.  The copy also carries the placement the
# Terminal's plan makes for this machine (how much of the model goes to the card, how much to the RAM).
# The server runs in that folder, so a relative path in a config (the log) lands there.
set -euo pipefail

here="$(dirname "$(readlink -f "$0")")"
share="$here/../share/strata"
state="${XDG_STATE_HOME:-$HOME/.local/state}/strata/nix"
mkdir -p "$state"
config="$state/strata.json"

# The command's own arguments: the command it runs and the run config it names (none when it names
# none).  The config's paths are resolved against the state folder, which is where the server runs.
command=""
named=""
previous=""
for argument in "$@"; do
  case "$previous" in
    --config|--profile) named="$argument" ;;
  esac
  case "$argument" in
    --config=*|--profile=*) named="${argument#*=}" ;;
  esac
  case "$argument" in
    -*) ;;
    *)
      if [ -z "$command" ]; then command="$argument"; fi
      ;;
  esac
  previous="$argument"
done

if [ -n "$named" ]; then
  config="$named"
elif [ "$command" = "serve" ] || [ "$#" -eq 0 ]; then
  # The server reads the package's own run config: the store's copy with the plan's caps and the
  # state folder's paths.
  "$here/python" "$share/plan_placement.py" "$share/terminal" "$share/strata.json" "$config" "$state"
  if [ "$command" = "serve" ]; then
    # The config comes first: a command of the user's that is missing its value then says so.
    set -- serve --config "$config" "${@:2}"
  else
    set -- serve --config "$config"
  fi
fi

cd "$state"

exec "$here/python" "$share/terminal/strata.py" "$@"
