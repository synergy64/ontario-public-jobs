#!/bin/bash
# Scrape the sources that refuse GitHub's servers, from this computer, and push
# the results. Started by launchd. It discards local changes, so it only ever
# runs in its own copy of the repo, never in a working copy.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin

# GitHub access: a key limited to this repo, kept in the macOS keychain (see
# README). Only the commands run through with_key see it, never the scraper.
KEY=$(security find-generic-password -a "$USER" -s ontario-public-jobs-key -w 2>/dev/null)
with_key() { GH_TOKEN="$KEY" GIT_TERMINAL_PROMPT=0 "$@"; }

main() {
  local home="$HOME/Library/Application Support/ontario-public-jobs"
  cd "$home/repo" || exit 1
  echo "=== $(date '+%F %T')"
  [ -n "$KEY" ] || echo "No limited key in the keychain; using this Mac's normal GitHub sign-in"
  for i in {1..20}; do  # the network can take a moment after waking
    curl -sfo /dev/null --max-time 10 https://github.com && break
    [ "$i" = 20 ] && { echo "No network"; exit 1; }
    sleep 15
  done

  for attempt in 1 2 3; do  # start over if the GitHub run pushed in the meantime
    git fetch -q origin main && git reset -q --hard origin/main || exit 1
    rm -f new_jobs.md
    "$home/venv/bin/python" -c "import requests, bs4, yaml, pypdf" 2>/dev/null || {
      python3 -m venv --clear "$home/venv" && "$home/venv/bin/pip" install -q -r requirements.txt; } || exit 1
    "$home/venv/bin/python" -m scraper.run --blocked || exit 1
    git add docs/data
    git diff --cached --quiet && { echo "No changes"; exit 0; }
    git -c user.name="job-scraper-bot" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
      commit -q -m "Update job postings from blocked sites $(date +%F)"
    if with_key git push -q origin HEAD:main; then
      echo "Pushed"
      # opened by a workflow, since GitHub doesn't email you about your own issues
      [ -s new_jobs.md ] && with_key gh workflow run alert.yml -f body="$(cat new_jobs.md)"
      exit 0
    fi
  done
  echo "Could not push"; exit 1
}
main
