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
#   3. builds the new version in a folder of its own (Python environment, the pages, and the compiled geometry
#      if the site file asks for it), as the build user;
#   4. runs the website's tests there; a failure stops here and the live site is untouched;
#   5. writes the website's settings for this server, points "current" at the new folder, restarts the service
#      and waits for the site to answer;
#   6. if it does not answer in time, points "current" back at the version before, restarts, and says so;
#   7. deletes versions older than the newest releases_kept.
#
# Every value (paths, names, port, timings) comes from the site file through render.py: none is written here.
# Steps 3 to 7 are run by the NEW version's copy of this script, so a fix to deploying arrives with the deploy.
#
# Root never runs or trusts a file the build could have written, and the build cannot reach the live site. The
# build (pip, npm, the tests) runs as the build user (build_user), never as the website's user, in the release
# folder, so for its duration that folder is the build user's. That user cannot trace or signal the running
# website (another user) nor open its data folder (the website's alone), and has no cron or at jobs (install.sh).
# Therefore:
#   - steps 3 to 7 run from a copy of deploy/ in a private folder of root's (mktemp), taken from the freshly
#     unpacked release before the build starts, never from the release folder itself;
#   - every command run as another user runs in a PID namespace of its own with its own /proc, so it sees no
#     other process, and when the command ends every process it started ends with it; the tests (and the
#     settings check) also in a network namespace of their own, so they reach no service of this machine's;
#   - to take the release back, root first moves it into a folder only root can open (so no process that is
#     not yet dead can find it by name), kills whatever the build user still has running, and only then gives
#     it to root: owner and group root, no ACLs, nobody but root may write it, no setuid/setgid bits; a check
#     refuses the release if anything is otherwise (or is a hard link). Then it gets its name back;
#   - then its deploy/ folder (what the next deploy and --rollback run), .release-commit and .web.toml are
#     written afresh: whatever the build left at those names is deleted first, so no file, symlink or open
#     file handle of the build reaches them; the packaged web.toml is read from root's repository, not from
#     the release.

set -euo pipefail
umask 022

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

say() { printf '%s\n' "$*"; }
fail() { printf 'deploy: %s\n' "$*" >&2; exit 1; }

usage() {
    say "usage: deploy.sh --site SITE_FILE [--dry-run | --again | --rollback]"
}

site=""
build=""
build_commit=""
games_seen=""
building=""            # with --build: the release folder being built, once it is known to be in releases_dir
staging=""             # while the release is taken back: the root-only folder it is in
tools=""               # with --build: this script's private copy (the folder holding deploy/)
build_previous=""      # the release that was live when the build began; empty when none was
build_state="building"
dry_run=false
again=false
rollback=false
while [ $# -gt 0 ]; do
    case "$1" in
        --site) [ $# -ge 2 ] || fail "--site needs the path of the site file"; site="$2"; shift ;;
        # The next three are passed by this script to the new version's copy of itself, and by nothing else.
        --build) [ $# -ge 2 ] || fail "--build needs a folder"; build="$2"; shift ;;
        --commit) [ $# -ge 2 ] || fail "--commit needs a version"; build_commit="$2"; shift ;;
        --games-seen) [ $# -ge 2 ] || fail "--games-seen needs a count"; games_seen="$2"; shift ;;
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
if [ "$(id -u)" -ne 0 ]; then
    fail "this must run as root: put sudo in front of the command"
fi

# Whatever stops a build: before the switch the new folder is removed and nothing else has changed; after it
# the version before is made live again. Defined here, before the trap that names it; what the "switched" case
# uses (go_back_to, the health values) exists by the time anything can be switched.
finish_build() {
    local code=$?
    trap - EXIT
    set +e
    rm -rf "$tools"  # this script's private copy, made by the hand-over below
    if [ "$code" -ne 0 ]; then
        case "$build_state" in
            building)
                [ -z "$staging" ] || rm -rf "$staging"
                [ -z "$building" ] || rm -rf "$building"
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

if [ -n "$build" ]; then
    # This script's private copy (made by the hand-over at the bottom): deleted however the build ends.
    tools="$(dirname "$here")"
    [[ "$(basename "$tools")" == armada-deploy.* ]] || fail "--build runs only from the copy deploy.sh makes"
    trap finish_build EXIT
fi

# One value of the site file (a list: one entry per line). A bad site file stops everything here.
cfg() { python3 "$here/render.py" --site "$site" get "$1"; }

releases_dir="$(cfg releases_dir)"
if [ -n "$build" ]; then
    [ "$(dirname "$build")" = "$releases_dir" ] || fail "--build takes a folder in $releases_dir"
    building="$build"  # from here on, a build that stops removes it (finish_build)
fi
service_user="$(cfg service_user)"
build_user="$(cfg build_user)"
build_stop_seconds="$(cfg build_stop_seconds)"
service_name="$(cfg service_name)"
data_dir="$(cfg data_dir)"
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
compile_geometry="$(cfg compile_geometry)"
mapfile -t rules_paths < <(cfg rules_paths)
mapfile -t test_paths < <(cfg test_paths)

commit_file=".release-commit"        # in each release folder: the version it was built from
release_web_config=".web.toml"       # in each release folder: the website's settings rendered for it
built_page="armada/web/static/index.html"
packaged_web_config="armada/web/web.toml"

# Run a command as another user, in a PID namespace of its own with its own /proc: it sees no process but its
# own (none of the live site's), and when the command ends the kernel ends every process it left running (no
# daemon of a package outlives it).
as_user() {
    local user="$1"
    shift
    unshare --pid --fork --kill-child --mount-proc -- runuser -u "$user" -- "$@"
}

# The same, also in a network namespace of its own with only its own loopback up: the command can reach no
# service of this machine's (the live site, Caddy, sshd) and nothing outside it. Root brings that loopback
# up inside the namespace, then becomes the user.
as_offline() {
    local user="$1"
    shift
    # shellcheck disable=SC2016  # expanded by that sh, from its own arguments
    unshare --net --pid --fork --kill-child --mount-proc -- sh -c 'ip link set lo up && exec runuser -u "$0" -- "$@"' \
        "$user" "$@"
}

# Building and testing run as the build user (never root, never the website's user), with a folder of its own
# as HOME for the caches of pip and npm (its login home is one it cannot write). Counting games runs as the
# website's user: it reads the data folder.
as_build() { as_user "$build_user" env HOME="$build_home" "$@"; }
as_build_offline() { as_offline "$build_user" env HOME="$build_home" "$@"; }
as_service() { as_user "$service_user" "$@"; }

# The release folders, oldest first (a dot-folder is a release being taken back, never a release).
releases() { find "$releases_dir" -mindepth 1 -maxdepth 1 -type d ! -name '.*' | sort; }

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

# The version a release folder was built from; empty when that is not known (no file, or not a commit id).
commit_of() {
    local text=""
    if [ -n "$1" ] && [ -f "$1/$commit_file" ]; then
        text="$(head -c 100 "$1/$commit_file")"
    fi
    if [[ "$text" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]]; then
        printf '%s\n' "$text"
    fi
}

# True when going from one version to the other changes the rules (rules_paths). A version that is not known,
# or that the repository no longer has (a rewritten branch), counts as a change.
rules_differ() {
    local from="$1" to="$2"
    [ -n "$from" ] && [ -n "$to" ] || return 0
    [ "$from" != "$to" ] || return 1
    if ! git_repo cat-file -e "$from^{commit}" 2>/dev/null \
            || ! git_repo cat-file -e "$to^{commit}" 2>/dev/null; then
        return 0
    fi
    ! git_repo diff --quiet "$from" "$to" -- "${rules_paths[@]}"
}

# Count the games in play, with the live release's own code (it wrote the data dir), as the website's user.
# Sets games (a number, or words when they could not be counted) and listing (one line per game).
games=""
listing=""
count_games() {
    local release="$1" counted
    if [ -n "$release" ] \
            && counted="$(as_service "$release/.venv/bin/python" "$release/deploy/unfinished_games.py" "$data_dir")"; then
        games="$(head -n 1 <<<"$counted")"
        listing="$(tail -n +2 <<<"$counted")"
    else
        games="an unknown number of"
        listing="  (The games in play could not be counted.)"
    fi
}

# Show the games counted by count_games and, if there are any, ask whether to go on (typed "yes" only; no
# answer is a no). Returns non-zero for any answer but yes.
confirm_games_in_play() {
    local question="$1" answer=""
    if [ "$games" = "0" ]; then
        say "No games are in play, so no game is affected."
        [ -z "$listing" ] || say "$listing"
        return 0
    fi
    say "Games in play right now: $games"
    say "$listing"
    say "Games in play may be ended by this change (the players are told so); finished games keep their results."
    if $dry_run; then
        say "A real deploy would ask here whether to go on."
        return 0
    fi
    read -r -p "$question Type yes to go on, anything else to stop: " answer || answer=""
    [ "$answer" = "yes" ]
}

# Wait for the site to answer, at most health_timeout_seconds in all (each try gets only the time left).
wait_until_answering() {
    local deadline=$((SECONDS + health_timeout_seconds)) left
    while left=$((deadline - SECONDS)); [ "$left" -gt 0 ]; do
        if curl --silent --fail --output /dev/null --max-time "$left" "$health_url"; then
            return 0
        fi
        sleep "$health_poll_seconds"
    done
    return 1
}

# Make a built release the live one: its settings, the "current" link, a restart, and the wait for an answer.
go_live() {
    local release="$1"
    install -m 0640 -o root -g "$service_user" "$release/$release_web_config" "$web_config"
    ln -sfn "$release" "$current_link.new"
    mv -T "$current_link.new" "$current_link"
    # A version that kept crashing may have used up systemd's start limit; that must not stop this restart.
    systemctl reset-failed "$service_name" 2>/dev/null || true
    systemctl restart "$service_name" || return 1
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
    local template installed rendered caddy_part
    rendered="$(mktemp)"
    caddy_part="Caddyfile.in:$(cfg caddyfile)"
    if [ "$(cfg web_server)" = existing ]; then
        caddy_part="Caddyfile.site.in:$(cfg site_block)"
    fi
    for template in "armada-web.service.in:$(cfg unit_file)" "$caddy_part"; do
        installed="${template#*:}"
        if python3 "$here/render.py" --site "$site" template "$here/${template%%:*}" "$rendered" \
                && [ -f "$installed" ] && ! cmp --silent "$rendered" "$installed"; then
            say "Note: $installed is not what this version would write. To update it, run:" \
                "sudo $current_link/deploy/install.sh --site $site"
            [ "$installed" != "$(cfg site_block)" ] \
                || say "Then put the new lines it shows in the Caddyfile of the Caddy that serves the site."
        fi
    done
    rm -f "$rendered"
}

# ---- steps 3 to 7: build a release folder and make it live (run from root's private copy of its deploy/) ----

in_release() { (cd "$building" && as_build "$@"); }
# For what needs no download: the tests, and the check of the settings (code of the build's, both).
offline_in_release() { (cd "$building" && as_build_offline "$@"); }

# Compile the geometry in the release, if the site file says to (compile_geometry). It is a speed-up only, so a
# step that fails does not stop the deploy: whatever was built is removed (as the build user, whose folder this
# still is) and the release runs the pure Python geometry. The test extra has the parity check's tools.
# Ctrl-C or a kill is no failed step: it stops the deploy, as in the steps around this one (finish_build cleans
# up). It needs the traps because the steps here are conditions, which "set -e" does not see, and because their
# status does not tell: pip and pytest catch Ctrl-C and exit like any failure. Bash runs a trap once the command
# it waits for has ended.
compile_geometry_in_release() {
    local failed=""
    [ "$compile_geometry" = true ] || return 0
    trap 'exit 130' INT
    trap 'exit 143' TERM
    say "Compiling the geometry ..."
    if ! in_release .venv/bin/pip install --quiet --disable-pip-version-check --editable ".[$python_extras,fast,test]"
    then
        failed="installing the compiler packages"
    elif ! offline_in_release .venv/bin/python -m armada.build_fast; then
        failed="compiling"
    # The parity test is skipped, not failed, when Python does not load the build, so that is asked first.
    elif ! offline_in_release .venv/bin/python -c \
            'import sys, armada.geometry; sys.exit(not armada.geometry.compiled())' \
            || ! offline_in_release .venv/bin/python -m pytest -m parity -q -p no:cacheprovider; then
        failed="the parity check"
    fi
    if [ -n "$failed" ]; then
        # What a failed step left must never go live, so if it cannot be removed the deploy does stop.
        offline_in_release .venv/bin/python -m armada.build_fast --clean \
            || fail "$failed failed and what was compiled could not be removed, so the deploy stops"
        say "The geometry is not compiled ($failed failed, see above): the site will run the pure Python geometry."
    fi
    trap - INT TERM
}

# Prints the first path under a folder that has an ACL (kept in these extended attributes); nothing if none has.
has_acl='
import os, sys
acl = {"system.posix_acl_access", "system.posix_acl_default"}
for folder, names, files in os.walk(sys.argv[1]):
    for path in [folder] + [os.path.join(folder, name) for name in names + files]:
        if not os.path.islink(path) and acl & set(os.listxattr(path)):
            sys.exit(print(path))
'

# Give a built release to root: owner and group root, no ACLs, writable by root only, no setuid/setgid or
# sticky bits; then refuse it if anything is otherwise. Nothing of the build can change it meanwhile (see
# take_back). Any hard link is refused, before the chown: one to a file outside the release could be a file of
# another user's that the chown would take, and find cannot tell such a link from two names inside the
# release, which a build (pip, npm, vite) never makes anyway. chown and chmod do not follow symbolic links inside
# the folder; a link's own mode does not matter.
make_root_only() {
    local release="$1" found
    found="$(find "$release" ! -type d -links +1 -print -quit)"
    [ -z "$found" ] || fail "the build left a hard link ($found); a release may not have any"
    chown -R root:root "$release"
    if command -v setfacl >/dev/null; then
        setfacl -R -P -b "$release"
    fi
    chmod -R u+rwX,go-w,a-st "$release"
    found="$(find "$release" \( ! -user root -o ! -group root -o -perm /6000 -o \( ! -type l -perm /022 \) \) \
        -print -quit)"
    [ -z "$found" ] || fail "$found could not be given to root alone"
    # Without setfacl an ACL cannot be removed, so a release that has one is refused.
    found="$(python3 -I -c "$has_acl" "$release")"
    [ -z "$found" ] || fail "$found has an ACL that could not be removed (install the acl package)"
}

# Kill every process of the build user (by real and by effective user) until none is left: one started
# outside a deploy's namespaces, or one that got out some other way, could still hold a file of the release
# open, or a folder of it as its working folder. Zombies hold nothing and are not counted. (ps rather than
# pgrep: pgrep counts zombies, and takes -U and -u together as both, not either.) First a kill(-1) as the build
# user, outside any namespace: the kernel signals every process of that user at once, so none can fork a
# child that a kill going through a list would miss; then pkill, for processes whose real and effective
# users differ.
stop_build_processes() {
    local deadline=$((SECONDS + build_stop_seconds)) left
    # shellcheck disable=SC2009
    while left="$(ps -o stat= -U "$build_user" -u "$build_user" | grep -cv '^Z' || true)"; [ "$left" != "0" ]; do
        [ "$SECONDS" -lt "$deadline" ] \
            || fail "$left processes of $build_user were still running after $build_stop_seconds seconds"
        runuser -u "$build_user" -- kill -KILL -1 2>/dev/null || true
        pkill -KILL -U "$build_user" || true
        pkill -KILL -u "$build_user" || true
    done
}

# Take a built release back from the build user. First it moves into a folder that only root can open, so no
# process can reach it by its path any more; then whatever the build user still has running is killed, so no
# process holds a file or folder of it either; then it is made root's alone, and only then gets its name back.
take_back() {
    local release="$1" held
    staging="$(mktemp -d "$releases_dir/.taking-back.XXXXXXXX")"  # root's, mode 0700
    held="$staging/release"
    mv -T "$release" "$held"
    stop_build_processes
    make_root_only "$held"
    mv -T "$held" "$release"
    rmdir "$staging"
    staging=""
}

build_and_switch() {
    local release="$1" new="$2"
    build_previous="$(live_release)"

    # A folder left by a deploy that was cut off while taking its release back (this deploy holds the lock).
    find "$releases_dir" -mindepth 1 -maxdepth 1 -type d -name '.taking-back.*' -exec rm -rf {} +

    say "Building version ${new:0:12} in $release ..."
    chown -R "$build_user:" "$release"
    in_release python3 -m venv .venv
    in_release .venv/bin/pip install --quiet --disable-pip-version-check --editable ".[$python_extras]"
    compile_geometry_in_release
    in_release npm --prefix web ci --no-audit --no-fund --no-update-notifier --loglevel=error
    in_release npm --prefix web run --silent build -- --logLevel warn
    [ -f "$release/$built_page" ] || fail "the pages were not built: $built_page is missing"

    say "Running the website's tests ..."
    offline_in_release .venv/bin/python -m pytest "${test_paths[@]}" -q -p no:cacheprovider

    # The build is over: the release goes back to root, so the running website can read its code, not change
    # it. What root runs or trusts later is then written afresh (see the top of this file).
    take_back "$release"
    rm -rf "${release:?}/deploy" "${release:?}/$commit_file" "${release:?}/$release_web_config"
    cp -R "$here" "$release/deploy"
    (set -o noclobber; printf '%s\n' "$new" >"$release/$commit_file")

    # The settings this release runs with: its own packaged web.toml (from root's repository: the release
    # folder's copy was the build's to change) under the site file's values. The server's own loader reads them
    # back here, which also proves the rulesets and data files are found from this folder.
    git_repo show "$new:$packaged_web_config" >"$tools/packaged-web.toml"
    python3 "$here/render.py" --site "$site" web-config "$tools/packaged-web.toml" "$release/$release_web_config"
    offline_in_release env -u ARMADA_WEB_DATA .venv/bin/python -W ignore -c \
        'import sys; from pathlib import Path; from armada.web.config import load_web_config; load_web_config(Path(sys.argv[1]))' \
        "$release/$release_web_config"

    # The build took minutes: if no game was in play when the deploy asked, look again before ending any.
    if [ "$games_seen" = "0" ]; then
        count_games "$build_previous"
        if [ "$games" != "0" ]; then
            say "Since this deploy began, a game has started."
            if ! confirm_games_in_play "Deploy anyway?"; then
                build_state=stopped
                rm -rf "$release"
                say "Stopped. Nothing was changed."
                exit 0
            fi
        fi
    fi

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
    done < <(releases | head -n "-$releases_kept")
    warn_if_changed
}

if [ -n "$build" ]; then
    [[ "$build_commit" =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]] || fail "--build needs --commit with the version's full id"
    build_and_switch "$build" "$build_commit"
    exit 0
fi

# ---- one deploy at a time ----

exec 9>"$lock_file"
flock --nonblock 9 || fail "another deploy is running (lock: $lock_file)"

# ---- --rollback ----

if $rollback; then
    live="$(live_release)"
    [ -n "$live" ] || fail "nothing is live yet, so there is nothing to go back from"
    before="$(releases | awk -v live="$live" '$0 < live' | tail -n 1)"
    [ -n "$before" ] || fail "there is no older version on this server to go back to"
    if rules_differ "$(commit_of "$live")" "$(commit_of "$before")"; then
        say "Going back changes the game's rules or engine (${rules_paths[*]})."
        count_games "$live"
        if ! confirm_games_in_play "Go back anyway?"; then
            say "Stopped. Nothing was changed."
            exit 0
        fi
    fi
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
old="$(commit_of "$live")"
say "Newest version: $(git_repo log -1 --format='%h %s (%cd)' --date=short "$new")"
if [ -n "$old" ]; then
    say "Live version:   ${old:0:12}"
elif [ -n "$live" ]; then
    say "Live version:   not known ($live has no readable $commit_file)"
else
    say "Live version:   none yet"
fi
if [ "$old" = "$new" ] && ! $again; then
    say "The newest version is already live. Nothing to do."
    exit 0
fi

# ---- step 2: games in play and a change of the rules ----

handover=()  # what the new version's copy is told about the games in play
if [ -n "$live" ] && rules_differ "$old" "$new"; then
    say "This version changes the game's rules or engine (${rules_paths[*]})."
    count_games "$live"
    if ! confirm_games_in_play "Deploy anyway?"; then
        say "Stopped. Nothing was changed."
        exit 0
    fi
    handover=(--games-seen "$games")
fi

release="$releases_dir/$(date -u +%Y%m%d-%H%M%S)-$(short "$new")"
if $dry_run; then
    say "Dry run: a deploy would now build version $(short "$new") in $release, run the tests (${test_paths[*]}),"
    say "switch $current_link to it, restart $service_name and wait up to $health_timeout_seconds seconds for $health_url."
    say "Nothing was changed."
    exit 0
fi

# ---- hand over to the new version's own copy of this script ----

# Unpacked by root, so nobody else has touched it yet; its deploy/ is copied to a folder only root can open,
# and that copy runs the build (the release folder itself is the build user's while it is built).
mkdir -p "$release"
tools="$(mktemp -d -t armada-deploy.XXXXXXXX)"
if ! git_repo archive "$new" | tar -x --no-same-owner --no-same-permissions -C "$release" \
        || [ ! -x "$release/deploy/deploy.sh" ] || ! cp -R "$release/deploy" "$tools/deploy"; then
    rm -rf "$release" "$tools"
    fail "version $(short "$new") could not be unpacked, or has no deploy/deploy.sh. Nothing was changed."
fi
exec "$tools/deploy/deploy.sh" --site "$site" --build "$release" --commit "$new" "${handover[@]}"
