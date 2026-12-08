#!/usr/bin/env bash
# Keep the free Render demo awake: Render puts a free service to sleep after 15 minutes with no visitors,
# and waking it takes about a minute, which a judge sees as a grey loading page.
#
# One run pings /healthz (no session, no cookie), waits GAP seconds, and pings again, so with the workflow
# starting a run every 10 minutes there is a ping about every 5, with room for GitHub starting runs late.
# Waking takes about a minute: each try waits up to 75 s, and a 502/503 while it wakes is tried again,
# up to WAKE_TRIES times (worst case about 6 minutes).
#
#   DEMO_URL=https://munshi-l95o.onrender.com scripts/keep_awake.sh
#   DEMO_URL=http://127.0.0.1:8000 GAP=2 scripts/keep_awake.sh      # try it locally
#
# It never fails the run: if the demo cannot be reached it says so as a warning, instead of a failure
# email every 10 minutes while Render is down.
set -u
URL="${DEMO_URL:-https://munshi-l95o.onrender.com}"
URL="${URL%/}/healthz"
GAP="${GAP:-290}"
WAKE_TRIES="${WAKE_TRIES:-4}"

ping_once() {
  local code start took
  for ((i = 1; i <= WAKE_TRIES; i++)); do
    start=$(date +%s)
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 75 "$URL" || true)
    took=$(( $(date +%s) - start ))
    if [[ "$code" =~ ^[234] ]]; then
      echo "awake: $URL answered $code in ${took}s (try $i)"
      return 0
    fi
    echo "not yet: $URL answered ${code:-nothing} after ${took}s (try $i of $WAKE_TRIES)"
    sleep 15
  done
  echo "::warning::$URL did not answer after $WAKE_TRIES tries"
  return 1
}

ping_once
sleep "$GAP"
ping_once
exit 0
