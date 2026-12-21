#!/usr/bin/env bash
# Deploy the newest version of the website on this server. Run it as root (with sudo); on the server it is
# installed as one command (the site file's deploy_command):
#
#     sudo armada-deploy              deploy the newest version of the branch
#     sudo armada-deploy --dry-run    download the newest version and say what a deploy would do; change nothing
#     sudo armada-deploy --again      build and switch even though the newest version is already live
#                                     (after changing the site file)
#     sudo armada-deploy --rollback   go back to the version that was live before this one
#
# What a deploy does, in order:
#   1. downloads the branch from GitHub with the server's read-only deploy key;
#   2. if the new version changes the rules (the site file's rules_paths) and games are in play, lists them
#      and asks before going on;
#   3. builds the new version in a folder of its own (Python environment, the pages), as the website's user;
#   4. runs the website's tests there; a failure stops here and the live site is untouched;
#   5. writes the website's settings for this server, points "current" at the new folder, restarts the service
#      and waits for the site to answer;
#   6. if it does not answer in time, points "current" back at the version before, restarts, and says so;
#   7. deletes versions older than the newest releases_kept.
#
# Every value (paths, names, port, timings) comes from the site file through render.py: none is written here.
# Steps 3 to 7 are run by the NEW version's copy of this script, so a fix to deploying arrives with the deploy.
#
# For tests only: when ARMADA_DEPLOY_TEST_SYSTEMCTL names a program, that program is run in place of systemctl,
# and nothing here needs root or changes users or file owners. Never set it on a real server.

set -euo pipefail
umask 022

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
test_systemctl="${ARMADA_DEPLOY_TEST_SYSTEMCTL:-}"

say() { printf '%s\n' "$*"; }
fail() { printf 'deploy: %s\n' "$*" >&2; exit 1; }

usage() {
    say "usage: deploy.sh --site SITE_FILE [--dry-run | --again | --rollback]"
}

site=""
build=""
dry_run=false
again=false
rollback=false
while [ $# -gt 0 ]; do
    case "$1" in
        --site) [ $# -ge 2 ] || fail "--site needs the path of the site file"; site="$2"; shift ;;
        --build) [ $# -ge 2 ] || fail "--build needs a folder"; build="$2"; shift ;;  # used by this script only
        --dry-run) dry_run=true ;;
        --again) again=true ;;
        --rollback) rollback=true ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; fail "unknown option: $1" ;;
    esac
    shift
done
[ -n "$site" ] || { usage >&2; fail "say which site file to use with --site"; }
[ -f "$site" ] || fail "there is no site file at $site"
if $rollback && { $dry_run || $again; }; then
    fail "--rollback goes with no other option"
fi
if [ -z "$test_systemctl" ] && [ "$(id -u)" -ne 0 ]; then
    fail "this must run as root: put sudo in front of the command"
fi

# One value of the site file (a list: one entry per line). A bad site file stops everything here.
cfg() { python3 "$here/render.py" --site "$site" get "$1"; }

service_user="$(cfg service_user)"
service_name="$(cfg service_name)"
data_dir="$(cfg data_dir)"
releases_dir="$(cfg releases_dir)"
current_link="$(cfg current_link)"
repo_dir="$(cfg repo_dir)"
build_home="$(cfg build_home)"
lock_file="$(cfg lock_file)"
web_config="$(cfg web_config)"
deploy_key="$(cfg deploy_key)"
known_hosts="$(cfg known_hosts)"
health_url="$(cfg health_url)"
health_timeout_seconds="$(cfg health_timeout_seconds)"
health_poll_seconds="$(cfg health_poll_seconds)"
releases_kept="$(cfg releases_kept)"
repo_url="$(cfg repo_url)"
branch="$(cfg branch)"
python_extras="$(cfg python_extras)"
mapfile -t rules_paths < <(cfg rules_paths)
mapfile -t test_paths < <(cfg test_paths)

commit_file=".release-commit"        # in each release folder: the version it was built from
release_web_config=".web.toml"       # in each release folder: the website's settings rendered for it
built_page="armada/web/static/index.html"
packaged_web_config="armada/web/web.toml"

# Run a command as the website's user (building and testing never run as root).
as_service() {
    if [ -n "$test_systemctl" ]; then
        "$@"
    else
        runuser -u "$service_user" -- env HOME="$build_home" "$@"
    fi
}

service() {
    if [ -n "$test_systemctl" ]; then
        "$test_systemctl" "$@"
    else
        systemctl "$@"
    fi
}

# Give a folder to a user, where that means something (not in tests).
give() {
    if [ -z "$test_systemctl" ]; then
        chown -R "$1" "$2"
    fi
}

git_repo() {
    GIT_SSH_COMMAND="ssh -i $deploy_key -o IdentitiesOnly=yes -o UserKnownHostsFile=$known_hosts -o StrictHostKeyChecking=yes" \
        git --git-dir "$repo_dir" "$@"
}

short() { git_repo rev-parse --short "$1"; }

# The release folder "current" points at; empty when nothing is live yet.
live_release() {
    if [ -L "$current_link" ]; then
        readlink -f "$current_link"
    fi
}

wait_until_answering() {
    local deadline=$((SECONDS + health_timeout_seconds))
    while [ "$SECONDS" -lt "$deadline" ]; do
        if curl --silent --fail --output /dev/null --max-time "$health_timeout_seconds" "$health_url"; then
            return 0
        fi
        sleep "$health_poll_seconds"
    done
    return 1
}

# Make a built release the live one: its settings, the "current" link, a restart, and the wait for an answer.
go_live() {
    local release="$1"
    if [ -n "$test_systemctl" ]; then
        install -m 0600 "$release/$release_web_config" "$web_config"
    else
        install -m 0640 -o root -g "$service_user" "$release/$release_web_config" "$web_config"
    fi
    ln -sfn "$release" "$current_link.new"
    mv -T "$current_link.new" "$current_link"
    service restart "$service_name" || return 1
    wait_until_answering
}

# Go back to a release that was live before, after a failed switch or for --rollback.
go_back_to() {
    local release="$1"
    if go_live "$release"; then
        say "The site is back on the version before ($(cut -c1-12 "$release/$commit_file")) and is answering."
    else
        say "The version before does not answer either. Look at the log: journalctl -u $service_name -n 50" >&2
        return 1
    fi
}

warn_if_changed() {
    # The service file and the Caddy file are written by install.sh. Say so when this version would write them
    # differently (new template, or a changed site file), since a deploy does not touch them.
    local template installed rendered
    rendered="$(mktemp)"
    for template in "armada-web.service.in:$(cfg unit_file)" "Caddyfile.in:$(cfg caddyfile)"; do
        installed="${template#*:}"
        if python3 "$here/render.py" --site "$site" template "$here/${template%%:*}" "$rendered" \
                && [ -f "$installed" ] && ! cmp --silent "$rendered" "$installed"; then
            say "Note: $installed is not what this version would write. To update it, run: sudo $here/install.sh --site $site"
        fi
    done
    rm -f "$rendered"
}

# ---- steps 3 to 7: build a release folder and make it live (run from that folder's own copy) ----

building=""            # the release folder being built
build_previous=""      # the release that was live when the build began; empty when none was
build_state="building"

# Whatever stops a build: before the switch the new folder is removed and nothing else has changed; after it
# the version before is made live again.
finish_build() {
    local code=$?
    trap - EXIT
    set +e
    if [ "$code" -ne 0 ]; then
        case "$build_state" in
            building)
                rm -rf "$building"
                say "The new version was NOT installed (see the error above). The live site was not touched." >&2
                ;;
            switched)
                say "The new version did not answer at $health_url within $health_timeout_seconds seconds." >&2
                if [ -n "$build_previous" ]; then
                    go_back_to "$build_previous"
                    rm -rf "$building"
                else
                    say "There is no version before this one to go back to. Look at the log:" \
                        "journalctl -u $service_name -n 50" >&2
                fi
                ;;
        esac
    fi
    exit "$code"
}

in_release() { (cd "$building" && as_service "$@"); }

build_and_switch() {
    local release="$1" new
    building="$release"
    build_previous="$(live_release)"
    new="$(cat "$release/$commit_file")"
    trap finish_build EXIT

    say "Building version ${new:0:12} in $release ..."
    give "$service_user:" "$release"
    in_release python3 -m venv .venv
    in_release .venv/bin/pip install --quiet --disable-pip-version-check --editable ".[$python_extras]"
    in_release npm --prefix web ci --no-audit --no-fund --no-update-notifier --loglevel=error
    in_release npm --prefix web run --silent build -- --logLevel warn
    [ -f "$release/$built_page" ] || fail "the pages were not built: $built_page is missing"

    say "Running the website's tests ..."
    in_release .venv/bin/python -m pytest "${test_paths[@]}" -q -p no:cacheprovider

    # The settings this release runs with: its own packaged web.toml under the site file's values. The server's
    # own loader reads them back here, which also proves the rulesets and data files are found from this folder.
    python3 "$here/render.py" --site "$site" web-config "$release/$packaged_web_config" "$release/$release_web_config"
    in_release env -u ARMADA_WEB_DATA .venv/bin/python -W ignore -c \
        'import sys; from pathlib import Path; from armada.web.config import load_web_config; load_web_config(Path(sys.argv[1]))' \
        "$release/$release_web_config"
    give root: "$release"  # the running website can read its code, not change it

    say "Switching to the new version and restarting ..."
    build_state=switched
    go_live "$release"
    build_state=live
    say "Version ${new:0:12} is live and answering at $health_url."

    # Delete old releases: keep the newest releases_kept, and always the live one.
    local old
    while IFS= read -r old; do
        if [ "$old" != "$release" ]; then
            rm -rf "$old"
            say "Deleted the old version in $old."
        fi
    done < <(find "$releases_dir" -mindepth 1 -maxdepth 1 -type d | sort | head -n "-$releases_kept")
    warn_if_changed
}

if [ -n "$build" ]; then
    build_and_switch "$build"
    exit 0
fi

# ---- one deploy at a time ----

exec 9>"$lock_file"
flock --nonblock 9 || fail "another deploy is running (lock: $lock_file)"

# ---- --rollback ----

if $rollback; then
    live="$(live_release)"
    [ -n "$live" ] || fail "nothing is live yet, so there is nothing to go back from"
    before="$(find "$releases_dir" -mindepth 1 -maxdepth 1 -type d | sort | awk -v live="$live" '$0 < live' | tail -n 1)"
    [ -n "$before" ] || fail "there is no older version on this server to go back to"
    say "Going back from $(basename "$live") to $(basename "$before") ..."
    if ! go_back_to "$before"; then
        say "Putting $(basename "$live") back ..." >&2
        go_live "$live" || true
        exit 1
    fi
    say "The next deploy installs the newest version again."
    exit 0
fi

# ---- step 1: download ----

say "Downloading branch $branch ..."
git_repo remote set-url origin "$repo_url"
git_repo fetch --quiet --prune origin "+refs/heads/$branch:refs/remotes/origin/$branch" \
    || fail "could not download from $repo_url. Is the deploy key still listed in GitHub (Settings, Deploy keys)?"
new="$(git_repo rev-parse --verify --quiet "refs/remotes/origin/$branch^{commit}")" \
    || fail "the repository has no branch called $branch"
live="$(live_release)"
old=""
if [ -n "$live" ] && [ -f "$live/$commit_file" ]; then
    old="$(cat "$live/$commit_file")"
fi
say "Newest version: $(git_repo log -1 --format='%h %s (%cd)' --date=short "$new")"
if [ -n "$old" ]; then
    say "Live version:   ${old:0:12}"
else
    say "Live version:   none yet"
fi
if [ "$old" = "$new" ] && ! $again; then
    say "The newest version is already live. Nothing to do."
    exit 0
fi

# ---- step 2: games in play and a change of the rules ----

rules_changed=false
if [ -n "$old" ] && [ "$old" != "$new" ]; then
    # An old version the repository no longer has (a rewritten branch) counts as changed.
    if ! git_repo cat-file -e "$old^{commit}" 2>/dev/null \
            || ! git_repo diff --quiet "$old" "$new" -- "${rules_paths[@]}"; then
        rules_changed=true
    fi
fi
if $rules_changed; then
    say "This version changes the game's rules or engine (${rules_paths[*]})."
    if counted="$(as_service "$live/.venv/bin/python" "$live/deploy/unfinished_games.py" "$data_dir")"; then
        games="$(head -n 1 <<<"$counted")"
        listing="$(tail -n +2 <<<"$counted")"
    else
        games="an unknown number of"
        listing="  (The games in play could not be counted.)"
    fi
    if [ "$games" = "0" ]; then
        say "No games are in play, so no game is affected."
        [ -z "$listing" ] || say "$listing"
    else
        say "Games in play right now: $games"
        say "$listing"
        say "Games in play may be ended by this update (the players are told so); finished games keep their results."
        if $dry_run; then
            say "A real deploy would ask here whether to go on."
        else
            read -r -p "Deploy anyway? Type yes to go on, anything else to stop: " answer || answer=""
            if [ "$answer" != "yes" ]; then
                say "Stopped. Nothing was changed."
                exit 0
            fi
        fi
    fi
fi

release="$releases_dir/$(date -u +%Y%m%d-%H%M%S)-$(short "$new")"
if $dry_run; then
    say "Dry run: a deploy would now build version $(short "$new") in $release, run the tests (${test_paths[*]}),"
    say "switch $current_link to it, restart $service_name and wait up to $health_timeout_seconds seconds for $health_url."
    say "Nothing was changed."
    exit 0
fi

# ---- hand over to the new version's own copy of this script ----

mkdir -p "$release"
if ! git_repo archive "$new" | tar -x --no-same-owner --no-same-permissions -C "$release" || [ ! -x "$release/deploy/deploy.sh" ]; then
    rm -rf "$release"
    fail "version $(short "$new") could not be unpacked, or has no deploy/deploy.sh. Nothing was changed."
fi
printf '%s\n' "$new" >"$release/$commit_file"
exec "$release/deploy/deploy.sh" --site "$site" --build "$release"
