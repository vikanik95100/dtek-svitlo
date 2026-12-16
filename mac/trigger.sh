#!/bin/bash
# Starts the DTEK check on GitHub by replacing the single commit on the `tick` branch.
# Never touches main or the working files. Run every 15 min by launchd
# (~/Library/LaunchAgents/com.svitlo.trigger.plist).
cd "$(dirname "$0")/.." || exit 1

export GIT_AUTHOR_NAME=svitlo GIT_AUTHOR_EMAIL=svitlo@localhost
export GIT_COMMITTER_NAME=svitlo GIT_COMMITTER_EMAIL=svitlo@localhost
export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="ssh -i $HOME/.ssh/dtek_svitlo_deploy -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=10 -o ServerAliveCountMax=2"

# Build the branch's tree in a throwaway index, so the real one is left alone.
idx=$(mktemp -d)
trap 'rm -rf "$idx"' EXIT
export GIT_INDEX_FILE="$idx/index"
blob=$(git hash-object -w mac/tick-branch/.github/workflows/tick.yml) || exit 1
git update-index --add --cacheinfo "100644,$blob,.github/workflows/tick.yml" || exit 1
tree=$(git write-tree) || exit 1
commit=$(git commit-tree "$tree" -m "tick $(date -u +%FT%TZ)") || exit 1

# Right after the Mac wakes the network may not be up yet.
for try in 1 2 3 4; do
  if out=$(git push -q --force origin "$commit:refs/heads/tick" 2>&1); then
    echo "$(date '+%F %T') ok"
    exit 0
  fi
  sleep 20
done
echo "$(date '+%F %T') FAILED: $out"
exit 1
