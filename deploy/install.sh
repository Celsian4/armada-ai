#!/usr/bin/env bash
# Set up the website on a fresh Debian or Ubuntu server, or bring an existing setup in line with the site file.
# Run it as root (with sudo) from a copy of this folder that has your site.toml in it:
#
#     sudo ./install.sh                    uses site.toml beside this script
#     sudo ./install.sh --site PATH        uses another site file (later runs: the one kept in config_dir)
#
# It is safe to run again: every step first looks at what is already there.
#
# What it does, in order:
#   1. checks the system (apt, a new enough Python);
#   2. installs the system packages, stops if another web server uses the public ports, then installs
#      Node.js (from NodeSource, when the server's is missing or too old to build the pages);
#   3. makes the website's user and its folders (the data folder is for that user alone), and a separate
#      user that builds new versions, with no login and no cron or at jobs;
#   4. makes a deploy key (it never leaves this server), shows its public half and where to add it in GitHub
#      as a read-only key, and waits until GitHub accepts it;
#   5. downloads the repository;
#   6. writes the service file and the deploy command, installs Caddy (from Caddy's own apt source) and
#      writes its file;
#   7. runs the first deploy (deploy.sh).
#
# It does not change the firewall. Every value comes from the site file through render.py: none is written here.

set -euo pipefail
umask 022
export DEBIAN_FRONTEND=noninteractive

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s ==\n' "$*"; }
fail() { printf 'install: %s\n' "$*" >&2; exit 1; }

site="$here/site.toml"
while [ $# -gt 0 ]; do
    case "$1" in
        --site) [ $# -ge 2 ] || fail "--site needs the path of the site file"; site="$2"; shift ;;
        -h | --help) say "usage: install.sh [--site SITE_FILE]"; exit 0 ;;
        *) fail "unknown option: $1 (usage: install.sh [--site SITE_FILE])" ;;
    esac
    shift
done

# ---- 1. the system ----

step "Checking this server"
[ "$(id -u)" -eq 0 ] || fail "this must run as root: put sudo in front of the command"
command -v apt-get >/dev/null || fail "this script is for Debian and Ubuntu servers (it installs with apt)"
[ -f "$site" ] || fail "there is no site file at $site. Copy site.example.toml to site.toml, fill in the first three values, and run this again."
if ! command -v python3 >/dev/null; then
    apt-get update --quiet
    apt-get install --yes --quiet python3
fi
# render.py reads the site file with Python's own TOML reader, which old Pythons do not have.
python3 -c 'import tomllib' 2>/dev/null \
    || fail "this server's Python ($(python3 --version 2>&1)) is too old for the website. Supported systems: Ubuntu 24.04 or newer, Debian 13 or newer."

cfg() { python3 "$here/render.py" --site "$site" get "$1"; }

subdomain="$(cfg subdomain)"
python_min="$(cfg python_min)"
node_min="$(cfg node_min)"
node_major="$(cfg node_major)"
service_user="$(cfg service_user)"
build_user="$(cfg build_user)"
cron_deny="$(cfg cron_deny)"
at_deny="$(cfg at_deny)"
service_name="$(cfg service_name)"
install_dir="$(cfg install_dir)"
releases_dir="$(cfg releases_dir)"
build_home="$(cfg build_home)"
data_dir="$(cfg data_dir)"
config_dir="$(cfg config_dir)"
site_file="$(cfg site_file)"
repo_dir="$(cfg repo_dir)"
repo_url="$(cfg repo_url)"
deploy_key="$(cfg deploy_key)"
known_hosts="$(cfg known_hosts)"
unit_file="$(cfg unit_file)"
caddyfile="$(cfg caddyfile)"
deploy_command="$(cfg deploy_command)"
keyring_dir="$(cfg keyring_dir)"
apt_sources_dir="$(cfg apt_sources_dir)"
mapfile -t apt_packages < <(cfg apt_packages)
mapfile -t public_ports < <(cfg public_ports)

# Keep a user from scheduling jobs with cron or at (a job would run outside any deploy, as that user), and
# change nothing for anyone else. The program reads the .allow file beside the .deny file if there is one
# (only the users listed there may), else the .deny file (all but those listed). With neither file, cron lets
# everybody ($3 true: a .deny file naming the user is made) but at lets only root ($3 false: nothing to do, and
# a .deny file would let every other user in).
deny_jobs() {
    local user="$1" deny="$2" open_without_lists="$3" allow="${2%.deny}.allow"
    if [ -f "$allow" ]; then
        if grep -qxF "$user" "$allow"; then
            grep -vxF "$user" "$allow" >"$allow.new" || true
            chmod --reference="$allow" "$allow.new"
            mv "$allow.new" "$allow"
        fi
    elif [ -f "$deny" ] || $open_without_lists; then
        if ! { [ -f "$deny" ] && grep -qxF "$user" "$deny"; }; then
            printf '%s\n' "$user" >>"$deny"
        fi
    fi
}

# True when version $1 is at least version $2 (numbers with dots).
at_least() { printf '%s\n%s\n' "$2" "$1" | sort --version-sort --check=quiet; }

python_has="$(python3 -c 'import platform; print(platform.python_version())')"
at_least "$python_has" "$python_min" \
    || fail "this server has Python $python_has and the website needs $python_min or newer. Supported systems: Ubuntu 24.04 or newer, Debian 13 or newer. (Nothing was installed.)"
say "Python $python_has: fine."

# ---- 2. packages ----

step "Installing system packages"
apt-get update --quiet
apt-get install --yes --quiet "${apt_packages[@]}"
install -d -m 0755 "$keyring_dir"

# Another web server on the public ports would fight Caddy for them: stop rather than break what is there.
for port in "${public_ports[@]}"; do
    listeners="$(ss --no-header --listening --tcp --numeric --processes "sport = :$port" | grep -v '"caddy"' || true)"
    if [ -n "$listeners" ]; then
        say "$listeners"
        fail "another program already listens on port $port (shown above). Caddy needs that port. Stop or remove that program first, then run this again. Nothing of the website was set up."
    fi
done
say "Ports ${public_ports[*]}: free (or already Caddy's)."

node_has=""
if command -v node >/dev/null; then
    node_has="$(node --version | tr -d v)"
fi
if [ -n "$node_has" ] && at_least "$node_has" "$node_min"; then
    say "Node.js $node_has: fine."
else
    if [ -n "$node_has" ]; then
        say "Node.js $node_has is older than the $node_min the pages need; it will be replaced."
    fi
    say "Installing Node.js $node_major from NodeSource ..."
    curl --fail --silent --show-error --location "$(cfg node_key_url)" | gpg --dearmor --yes -o "$keyring_dir/nodesource.gpg"
    say "deb [signed-by=$keyring_dir/nodesource.gpg] $(cfg node_repo_url)/node_$node_major.x $(cfg node_repo_suite)" >"$apt_sources_dir/nodesource.list"
    apt-get update --quiet
    apt-get install --yes --quiet nodejs
    node_has="$(node --version | tr -d v)"
    at_least "$node_has" "$node_min" || fail "Node.js is $node_has after installing, still older than $node_min"
fi

# ---- 3. the website's user and folders ----

step "Making the website's user, the build user and their folders"
if id -u "$service_user" >/dev/null 2>&1; then
    say "User $service_user is already there."
else
    useradd --system --user-group --home-dir "$data_dir" --no-create-home --shell /usr/sbin/nologin "$service_user"
    say "Made user $service_user for the website (no password, cannot log in)."
fi
# New versions are built and tested as a user of their own: it cannot trace or signal the running website
# (another user), cannot open the data folder, and has no files of the website's to read.
if id -u "$build_user" >/dev/null 2>&1; then
    say "User $build_user is already there."
else
    useradd --system --user-group --home-dir "$build_home" --no-create-home --shell /usr/sbin/nologin "$build_user"
    say "Made user $build_user for building new versions (no password, cannot log in)."
fi
deny_jobs "$build_user" "$cron_deny" true
deny_jobs "$build_user" "$at_deny" false
say "User $build_user may not use cron or at ($cron_deny, $at_deny)."
install -d -m 0755 "$install_dir" "$releases_dir"
# The build's home holds only the caches of pip and npm; one another user had (an older setup) is started afresh.
if [ -d "$build_home" ] && [ "$(stat -c %U "$build_home")" != "$build_user" ]; then
    rm -rf "$build_home"
fi
install -d -m 0700 -o "$build_user" -g "$build_user" "$build_home"
# Saved games hold each player's secret seat token: the folder is for the website's user alone.
install -d -m 0700 -o "$service_user" -g "$service_user" "$data_dir"
install -d -m 0750 -o root -g "$service_user" "$config_dir"
if [ "$(readlink -f "$site")" != "$(readlink -f "$site_file")" ]; then
    install -m 0640 -o root -g "$service_user" "$site" "$site_file"
    say "Your site file is now kept at $site_file. Later changes go there."
fi
site="$site_file"

# ---- 4. the deploy key ----

step "Deploy key for the private repository"
case "$repo_url" in
    git@*:*/*) ;;
    *) fail "repo_url must be the SSH form GitHub shows (as in site.example.toml), got $repo_url" ;;
esac
repo_host="${repo_url#git@}"
repo_host="${repo_host%%:*}"
repo_path="${repo_url#*:}"
repo_path="${repo_path%.git}"

if [ ! -s "$known_hosts" ]; then
    # GitHub publishes its SSH host keys over HTTPS; with them git can tell it really is talking to GitHub.
    github_keys_url="$(cfg github_keys_url)"
    curl --fail --silent --show-error --location "$github_keys_url" --output "$known_hosts.json" \
        || fail "could not get GitHub's host keys from $github_keys_url (is the server online?)"
    if ! python3 -c 'import json, sys
for key in json.load(open(sys.argv[2]))["ssh_keys"]:
    print(sys.argv[1], key)' "$repo_host" "$known_hosts.json" >"$known_hosts.new" 2>/dev/null || [ ! -s "$known_hosts.new" ]; then
        fail "GitHub's host keys at $github_keys_url could not be read"
    fi
    rm -f "$known_hosts.json"
    mv "$known_hosts.new" "$known_hosts"
fi
if [ ! -f "$deploy_key" ]; then
    ssh-keygen -q -t ed25519 -N "" -C "$service_name deploy key on $(hostname)" -f "$deploy_key"
    say "Made a new deploy key. Its private half stays in $deploy_key on this server."
fi
chmod 0600 "$deploy_key"
chown root:root "$deploy_key"

git_ssh="ssh -i $deploy_key -o IdentitiesOnly=yes -o UserKnownHostsFile=$known_hosts -o StrictHostKeyChecking=yes"
can_read_repository() { GIT_SSH_COMMAND="$git_ssh" git ls-remote --heads "$repo_url" >/dev/null 2>&1; }

until can_read_repository; do
    say ""
    say "GitHub does not know this server's key yet. Add it once, as a read-only key:"
    say "  1. Open the repository on GitHub, then Settings, then Deploy keys, then \"Add deploy key\""
    say "     (direct link: https://$repo_host/$repo_path/settings/keys/new)."
    say "  2. Title: anything, for example \"$subdomain server\"."
    say "  3. Key: paste this whole line:"
    say ""
    say "     $(cat "$deploy_key.pub")"
    say ""
    say "  4. Leave \"Allow write access\" UNTICKED, and press \"Add key\"."
    say ""
    if ! read -r -p "Press Enter here when the key is added (Ctrl+C to stop; running this script again continues here): " _ </dev/tty; then
        fail "nobody is at the keyboard to confirm. Add the key above in GitHub and run this script again."
    fi
done
say "GitHub accepts the deploy key."

# ---- 5. the repository ----

step "Downloading the repository"
if [ -d "$repo_dir" ]; then
    say "Already downloaded to $repo_dir."
else
    GIT_SSH_COMMAND="$git_ssh" git clone --quiet --bare "$repo_url" "$repo_dir"
fi

# ---- 6. service file, Caddy file, deploy command ----

step "Writing the service, Caddy and deploy command files"
rendered="$(mktemp -d)"
trap 'rm -rf "$rendered"' EXIT
python3 "$here/render.py" --site "$site" template "$here/armada-web.service.in" "$rendered/unit"
python3 "$here/render.py" --site "$site" template "$here/Caddyfile.in" "$rendered/Caddyfile"
python3 "$here/render.py" --site "$site" template "$here/armada-deploy.in" "$rendered/deploy-command"

install -m 0644 "$rendered/unit" "$unit_file"
systemctl daemon-reload
systemctl enable --quiet "$service_name"
say "Service $service_name: $unit_file (starts by itself when the server boots)."

caddy_is_new=false
if command -v caddy >/dev/null; then
    say "Caddy is already installed: $(caddy version | cut -d' ' -f1)."
else
    say "Installing Caddy from its own package source ..."
    curl --fail --silent --show-error --location "$(cfg caddy_key_url)" | gpg --dearmor --yes -o "$keyring_dir/caddy-stable.gpg"
    say "deb [signed-by=$keyring_dir/caddy-stable.gpg] $(cfg caddy_repo_url) $(cfg caddy_repo_suite)" >"$apt_sources_dir/caddy-stable.list"
    apt-get update --quiet
    apt-get install --yes --quiet caddy
    caddy_is_new=true
fi

# Caddy's file is replaced only when Caddy was installed just now, or the file is ours from an earlier run, or
# it is the untouched one Caddy's package came with. Anything else is somebody's own settings: stop and say so.
ours="$config_dir/Caddyfile.installed"
if ! $caddy_is_new && [ -f "$caddyfile" ] && ! { [ -f "$ours" ] && cmp --silent "$caddyfile" "$ours"; }; then
    packaged_sum="$(dpkg-query --show --showformat='${Conffiles}\n' caddy 2>/dev/null | awk -v file="$caddyfile" '$1 == file { print $2 }')"
    if [ "$(md5sum "$caddyfile" | cut -d' ' -f1)" != "$packaged_sum" ]; then
        say "The website's part would be:"
        say ""
        cat "$rendered/Caddyfile"
        say ""
        fail "$caddyfile has settings of its own, so it was not replaced. If Caddy serves nothing else here, move that file away and run this again; otherwise add the lines above to it by hand."
    fi
fi
if ! caddy_says="$(caddy validate --config "$rendered/Caddyfile" --adapter caddyfile 2>&1)"; then
    say "$caddy_says"
    fail "Caddy does not accept the file made for it (Caddy's own words are above). $caddyfile was not changed."
fi
install -m 0644 "$rendered/Caddyfile" "$caddyfile"
install -m 0644 "$rendered/Caddyfile" "$ours"
systemctl enable --quiet --now caddy
systemctl reload caddy
say "Caddy: $caddyfile (serves https://$subdomain and gets its certificate by itself)."

install -m 0755 "$rendered/deploy-command" "$deploy_command"
say "Deploy command: $deploy_command"

# ---- 7. the first deploy ----

step "Deploying"
"$here/deploy.sh" --site "$site" --again

step "Done"
say "The site should now be at https://$subdomain (the first visit can take a minute while Caddy gets the certificate)."
say ""
say "Two things this script cannot do for you:"
say "  - Firewall: ports ${public_ports[*]} must be open to the internet (at your hosting provider's firewall and on"
say "    this server). This script did not change any firewall rule."
say "  - DNS: $subdomain must point at this server. Right now it points to:"
resolved="$(getent ahosts "$subdomain" | awk '{ print $1 }' | sort -u | tr '\n' ' ' || true)"
say "      ${resolved:-(nothing: the name does not exist yet. Add an A record for it at your DNS provider.)}"
say "    and this server's own addresses are: $(hostname -I 2>/dev/null || true)"
say ""
say "To deploy a new version later: sudo $deploy_command"
say "To read the website's log:      journalctl -u $service_name -n 100"
