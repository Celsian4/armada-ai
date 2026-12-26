# Putting the website on your server

These are the steps to install the Armada website on a VPS (a rented Linux server), to update it, and to look
after it. Commands in grey boxes are typed in a terminal. Names such as `armada-web` and `/opt/armada-web` are
the ones `site.example.toml` starts with; if you change them in your site file, use yours.

Nothing here runs by itself: the site changes only when you run a command.

## What you need

- A server running **Ubuntu 24.04 or newer, or Debian 13 or newer**, that you can log in to over SSH (a remote
  terminal) with a user that may use `sudo` (run commands as the administrator).
- Nothing else on that server serving web pages (nothing using ports 80 and 443). The install script checks
  and stops if something is. The exception is a Caddy that is already there for another site: see
  [A server that already runs Caddy](#a-server-that-already-runs-caddy).
- The address you want for the site, for example `armada.yourdomain.com` (a "subdomain" of your domain).
- Ports 80 and 443 open to the internet in the server's firewall and, if your hosting provider has one, in
  theirs. The install script does not change any firewall.

## First install

1. **Point the address at the server.** At your DNS provider (where your domain's records are edited), add an
   `A` record: name `armada` (the part before your domain), value the server's IPv4 address. If the server
   also has an IPv6 address, add an `AAAA` record with it. A record for the bare domain (`yourdomain.com`)
   does not cover `armada.yourdomain.com`: the subdomain needs its own. Check it from your own computer:

   ```bash
   nslookup armada.yourdomain.com
   ```

   It should print the server's address. A new record can take a few minutes to appear.

2. **Copy this folder to the server.** On your own computer, in the project folder:

   ```bash
   scp -r deploy YOU@SERVER-ADDRESS:armada-deploy
   ```

   To copy a newer version of the folder over it later, use `scp -r deploy/. YOU@SERVER-ADDRESS:armada-deploy/`
   (your `site.toml` there stays).

3. **Fill in your site file.** Log in to the server (`ssh YOU@SERVER-ADDRESS`), then:

   ```bash
   cd armada-deploy
   cp site.example.toml site.toml
   nano site.toml
   ```

   Change the first three values: `subdomain` (the address from step 1, without `https://`), `repo_url` (on
   the repository's GitHub page: the green "Code" button, "SSH" tab) and `branch` (normally `main`). Leave
   the rest. Save with Ctrl+O, Enter, and leave with Ctrl+X.

4. **Run the install script.**

   ```bash
   sudo ./install.sh
   ```

   It installs what the site needs (Caddy, the program that serves the site over HTTPS; Python; Node.js, used
   to build the pages), makes a separate user for the website and another one that builds new versions, and
   then stops to show you a **deploy key**: a
   line starting with `ssh-ed25519`. The key lets this server download the private repository and nothing
   else.

5. **Add the deploy key in GitHub.** Open the repository on GitHub, then Settings, then Deploy keys, then
   "Add deploy key". Give it any title, paste the whole line, leave **"Allow write access" unticked**, and
   press "Add key". Back in the terminal, press Enter. The script downloads the project, builds it, runs its
   tests and starts the site. This takes a few minutes.

6. **Check the site.** Open `https://armada.yourdomain.com` in a browser. The very first visit can take up to
   a minute while Caddy fetches the HTTPS certificate (it does that by itself, and renews it by itself).
   Create a game and open the join link on a second device to see that the two connect.

If the script stops with a message, fix what it says and run `sudo ./install.sh` again: it is safe to run as
often as needed, and it carries on where it stopped.

## A server that already runs Caddy

If a Caddy for another site already holds ports 80 and 443, it can serve this site too. The install script then
installs no Caddy, and you add a few lines to the one you have. These steps are for a Caddy in a Docker
container; `CADDY` stands for the container's name, the last column of
`sudo docker ps --filter publish=443`. (For a Caddy installed on the server itself, set only `web_server` in
step 2, skip steps 1, 4 and 5, and edit and reload that Caddy the way you usually do.)

1. **Find Docker's address on this server.** A container cannot reach `127.0.0.1` of the server, so the website
   listens on Docker's own address there, which the internet cannot reach:

   ```bash
   ip -4 address show docker0
   ```

   It is the number after `inet`, without the `/16`: usually `172.17.0.1`. Use this address only, never the one
   of the server's own network connection: that could let the internet in past Caddy. (This needs Docker from
   its apt package, not from snap: the website waits for the first to start after a reboot.)

2. **Say so in the site file.** Add these two lines to `site.toml`, above the `[web]` line (change the values if
   the lines are already there):

   ```toml
   web_server = "existing"
   app_host = "172.17.0.1"
   ```

3. **Run the install script** (`sudo ./install.sh`), as in the first install. At the end it shows the lines for
   your Caddy. They are also kept in `/etc/armada-web/Caddyfile.site`.

4. **Check that the container reaches the website:**

   ```bash
   sudo docker exec CADDY wget -qO- -T 5 http://172.17.0.1:8780/api/options
   ```

   It should print a long line of text. If it times out, the server's firewall is in the way. With `ufw`, this
   lets in the ranges Docker takes its networks from; it does not touch the other site:

   ```bash
   sudo ufw allow from 172.16.0.0/12 to 172.17.0.1 port 8780 proto tcp
   sudo ufw allow from 192.168.0.0/16 to 172.17.0.1 port 8780 proto tcp
   ```
   (The same commands with `sudo ufw delete allow ...` take the rules away again.)

5. **Find your Caddy's file.** The first command shows how that Caddy was started, the second its folders on the
   server and in the container:

   ```bash
   sudo docker inspect CADDY --format '{{.Path}} {{join .Args " "}}'
   sudo docker inspect CADDY --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}'
   ```

   The path after `--config` in the first (normally `/etc/caddy/Caddyfile`) is the file **in the container**:
   `INSIDE` below. In the second, find the line whose right side is that path or its folder: the left side is
   the same file (or folder) **on the server**: `OUTSIDE` below. If there is no `--config`, or no such line,
   stop here: this Caddy gets its settings some other way, and these steps could break the other site.

6. **Add the lines.** Make a copy first, then open the file and paste the lines from step 3 at the end. Change
   nothing else. (If Armada lines from an earlier run are there, replace them.)

   ```bash
   sudo cp OUTSIDE ~/Caddyfile.before
   sudo nano OUTSIDE
   ```

   If the other site is deployed from a repository, make the same change there too, or its next deploy will
   remove the lines.

7. **Check, then load.** Run these one at a time, and go on only if each does what it should:

   ```bash
   sudo docker exec CADDY grep armada.yourdomain.com INSIDE
   sudo docker exec CADDY caddy validate --adapter caddyfile --config INSIDE
   sudo docker exec CADDY caddy reload --adapter caddyfile --config INSIDE
   ```

   The first must print the line with the address (if it prints nothing, the container does not see your
   change: do not go on). The second must end with `Valid configuration`. The third loads the file without
   stopping the other site; pages that keep a live connection open may reconnect. If the third says
   `connection refused`, that Caddy takes no reloads: `sudo docker restart CADDY` does it, with the other
   site away for a few seconds.

   To undo everything: `sudo cp ~/Caddyfile.before OUTSIDE`, then the third command (or the restart) again.

Keep `log_skip` and `handle_errors` in the lines: they keep the players' secret seat tokens out of that
Caddy's logs. Its `debug` option would log them all the same, so leave that off.

## Deploying an update

Log in to the server and run:

```bash
sudo armada-deploy
```

That is the whole deploy. It downloads the newest version of the branch, builds it in a new folder beside
the live one, runs the website's tests, and only then switches over and restarts the site (a pause of a few
seconds; games are saved, and players reconnect by themselves). If the new version fails its tests, nothing
changes. If it does not answer after the restart, the script puts the previous version back and tells you.

**If it asks about games in play.** When an update changes the game's rules or engine and people are in the
middle of a game, the script lists those games and asks whether to go on. Games in play may be ended by such
an update (the players see a message saying so); finished games keep their results. Type `yes` to deploy
anyway, or anything else to stop and try again later. If no game was in play when it started but one has
begun by the time the new version is built, it asks once more just before switching.

To see what a deploy would do without changing anything:

```bash
sudo armada-deploy --dry-run
```

## Faster bots: compiled geometry (optional)

The bots spend much of their thinking time on the game's geometry, which can be compiled to run faster (the games
play out the same). It is off unless you switch it on. Deploy this version once first (an older one refuses a site
file with the new line), then:

1. Install a C compiler and Python's headers: `sudo apt install build-essential python3-dev`
2. Add `compile_geometry = true` to `/etc/armada-web/site.toml`, above the `[web]` line, and run
   `sudo armada-deploy --again`.

Every deploy then compiles the new version and checks that it plays the same games as without compiling, which
takes a few minutes longer. If installing the compiler packages, compiling or that check fails, the deploy says
which, and goes on: the site runs without the compiled geometry. Only if what was compiled cannot be removed again
does the deploy stop, with the live site untouched; Ctrl-C stops it here as in any other build step. To switch it
off, remove the line and run `sudo armada-deploy --again`. Before going back (`--rollback`) to a version from before
this setting, note that deploys run by that version refuse the line: remove it first.

## Looking at the logs

The website's log (what it did, and any errors), newest 100 lines:

```bash
journalctl -u armada-web -n 100
```

Follow it live (Ctrl+C to stop): `journalctl -u armada-web -f`. Is it running: `systemctl status armada-web`.
Caddy's log (certificates, HTTPS): `journalctl -u caddy -n 100`.

## Backing up the saved games

Everything the site remembers (lobbies, games in play, finished games) is in one folder, `/var/lib/armada-web`.
The backup holds the secret keys that let each player back into their seat, so it is made readable by you
alone (`umask 077`) and handed to you rather than left to the administrator:

```bash
(umask 077; sudo tar -czf - -C /var/lib armada-web > armada-backup-$(date +%F).tar.gz)
chmod 600 armada-backup-*.tar.gz
```

Then fetch the file to your own computer (from your computer: `scp YOU@SERVER-ADDRESS:armada-backup-*.tar.gz .`)
and keep it private there too (on Linux or macOS: `chmod 600 armada-backup-*.tar.gz`).

To restore a backup onto the server:

```bash
sudo systemctl stop armada-web
sudo tar -xzf armada-backup-DATE.tar.gz -C /var/lib
sudo systemctl start armada-web
```

Deploys never touch this folder.

## Going back to the previous version

```bash
sudo armada-deploy --rollback
```

This switches to the version that was live before the current one and restarts the site. If that version
has other rules or another engine and games are in play, it lists them and asks first, as a deploy does
(type `yes` to go on). The server keeps the
last five versions, so you can run it more than once to go further back. The next `sudo armada-deploy` installs
the newest version again, so fix the problem in the project first.

## Changing settings later

Your settings live on the server in `/etc/armada-web/site.toml` (edit with `sudo nano /etc/armada-web/site.toml`).

- A website setting (the `[web]` part at the bottom): edit, then `sudo armada-deploy --again`.
- Anything else (address, port, folders): edit, then run the install script again:

  ```bash
  sudo /opt/armada-web/current/deploy/install.sh --site /etc/armada-web/site.toml
  ```

  With an existing Caddy, then replace the Armada lines in its file with the ones the script shows (steps 6
  and 7 of [A server that already runs Caddy](#a-server-that-already-runs-caddy)).

## If something goes wrong

With an existing Caddy in a container, its log is `sudo docker logs --tail 50 CADDY` (instead of
`journalctl -u caddy` and `systemctl status caddy` below), and the page says "The Armada website is not
answering right now" instead of "502": look at the website's own log as below, and if that is fine, repeat step
4 of [A server that already runs Caddy](#a-server-that-already-runs-caddy) to check the firewall.

- **The browser says the site cannot be reached.** Check the address points at the server (`nslookup`, step 1)
  and that ports 80 and 443 are open in the firewall. Then `systemctl status caddy`.
- **The browser shows a certificate warning.** Caddy could not get the certificate yet, nearly always because
  of DNS or the firewall. Fix those, then `sudo systemctl restart caddy` and look at `journalctl -u caddy -n 50`.
- **The page loads but shows an error, or "502".** The website itself is not running. Look at
  `journalctl -u armada-web -n 50`, then try `sudo systemctl restart armada-web`.
- **A deploy says it could not download.** The deploy key was removed in GitHub, or the repository moved. Run
  the install script again (see "Changing settings later"): it shows the key and where to add it.
- **A deploy says the new version was not installed.** The build or the tests failed; the live site was not
  touched. The error is shown above that line: it is a problem in the project, not on the server.
- **A deploy says the site is back on the version before.** The new version did not start. The site is
  running the old version; the reason is in `journalctl -u armada-web -n 100`.
- **"Another deploy is running".** Wait for it to finish. If none is, the server was cut off mid-deploy: run
  the command again.
- **A deploy says processes of `armada-build` were still running.** Something the build started could not be
  stopped (rare: a program stuck on a disk). Nothing was installed; `ps -u armada-build` shows it. Restart the
  server if it does not go away, then deploy again.
- **The disk is full.** Old versions are in `/opt/armada-web/releases`; lower `releases_kept` in the site file
  and deploy again.

## What is where on the server

| What | Where |
| --- | --- |
| Your settings | `/etc/armada-web/site.toml` |
| The website's settings as running (written by each deploy, do not edit) | `/etc/armada-web/web.toml` |
| The deploy key (private half; never copy it anywhere) | `/etc/armada-web/deploy_key` |
| Saved lobbies and games (back this up) | `/var/lib/armada-web` |
| The code: one folder per version, `current` is the live one | `/opt/armada-web` |
| The build's caches (pip, npm; safe to delete) | `/opt/armada-web/build-home` |
| What keeps both users off SSH (written by the install script) | `/etc/ssh/sshd_config.d/armada-web.conf` |
| Caddy's settings (written by the install script) | `/etc/caddy/Caddyfile` |
| The lines for an existing Caddy (written by the install script) | `/etc/armada-web/Caddyfile.site` |
| The service (written by the install script) | `/etc/systemd/system/armada-web.service` |

## For whoever maintains these scripts

- `site.example.toml` lists every setting, with a comment each; `render.py` refuses a site file with a key
  that is not in it. The scripts and the `*.in` templates hold no values of their own.
- With `compile_geometry = true` the build installs the `fast` and `test` extras, runs `python -m armada.build_fast`
  and, once Python loads the build, `pytest -m parity`; all but the install run with no network. A failure removes
  the build (`armada.build_fast --clean`) and the deploy goes on; if that removal fails, the deploy stops, so that
  a leftover build never goes live. Ctrl-C or a kill in these steps stops the deploy (traps in
  `compile_geometry_in_release`; `tests/deploy/test_deploy_interrupt.py`).
- `deploy.sh` downloads and asks, then hands over to the new version's own copy of itself to build, test,
  switch, check and tidy, so a fix to deploying arrives with the deploy that carries it.
- Two users, made by `install.sh` (names in the site file): `service_user` runs the website, `build_user`
  builds and tests new versions. Neither can log in: no password, a `nologin` shell, a login home neither can
  write (`account_home`, by default `/nonexistent`, so neither can leave itself an SSH key in `~/.ssh`; a
  nologin shell does not stop `ssh -N` with port forwarding), and both named in `DenyUsers` in a file of
  sshd's drop-in folder (`sshd_dropin`, written only when `sshd_config` reads that folder, as on Debian 11+
  and Ubuntu 22.04+, checked with `sshd -t` before sshd reloads; otherwise the line to add is shown). An
  account already there under either name is taken only if it is a system account (uid up to `SYS_UID_MAX` of
  `/etc/login.defs`, else the site file's `system_uid_max`) with a `nologin` or `false` shell. An older setup's
  users are moved to `account_home` (`usermod`, after stopping the website and ending the user's processes,
  an SSH session opened earlier included; the deploy at the end of `install.sh` starts the website again). The build (pip, npm, the tests) runs code from the
  internet, so it must not be able to reach the live site: as another user it cannot trace or signal the
  website's process (not even where `kernel.yama.ptrace_scope` is 0, as on Debian), cannot open the data
  folder (the website's alone, 0700) or the settings folder, and owns no file of the website's. The website's
  user never owns or writes a release. The build needs nothing of the website's: a folder of its own
  (`build-home`, for pip's and npm's caches, given as `HOME` to its commands only), the release folder it
  builds and the programs everyone may run. The tests (and the settings check after them) also run in a
  network namespace of their own with only their own loopback up (`unshare --net`), so code of the build's
  reaches no service of this machine's; pip and npm need the network, so their steps keep it.
  The build user may not use cron (`install.sh` adds it to `cron_deny`) or at (added to `at_deny` when that
  file is there; with neither `at.allow` nor `at.deny` only root may use at, and making `at.deny` would open
  it to every other user, so nothing is written then; run `install.sh` again after installing `at`). If an
  `.allow` file exists, the user is taken off it.
- Root never runs or trusts a file the build could have written. The build runs as the build user inside the
  new release folder, so a bad package could change anything in that folder while it builds. So: the
  hand-over runs the new `deploy.sh` from a copy of `deploy/` in a private `mktemp` folder of root's, taken from
  the release right after root unpacked it and before the build starts. Every command run as another user runs
  in PID and mount namespaces of its own (`unshare --pid --fork --kill-child --mount-proc`): it sees only its
  own processes in `/proc`, and when it ends every process it started ends with it.
- Taking the release back after the build, in this order: it is moved (one rename) into a fresh folder of
  root's, mode 0700, inside the releases folder, so from then on no process can reach it by its path; every
  process of the build user is killed (`kill -KILL -1` run as that user, which reaches all of them at once so
  none can fork away, then `pkill -KILL` by real and effective user, until `ps` shows none: one
  started outside the deploy, or one holding a file of the release open, would otherwise outlive the checks);
  then a release with a hard link is refused (one to a file outside could be another user's, which the chown
  would take; `find` cannot tell that from two names inside the release, and a build makes none); then owner
  and group root, ACLs removed (`setfacl`, from the `acl` package that `install.sh` installs; without it a
  release with an ACL is refused), writable by root only, no setuid, setgid or sticky bits, and a release that
  is otherwise afterwards is refused; and only then does it get its name back. With nothing of the build left
  running and the folder out of reach, nothing can change it between the checks (no new hard link, no file
  swapped for a symbolic link, no file still open for writing). Only then are `deploy/` (what the next deploy
  and `--rollback` run), `.release-commit` and `.web.toml` written in it: whatever the build left at those
  names is deleted first, and `render.py web-config` refuses to write over anything that exists. The commit
  ids read back from releases must look like commit ids before git sees them. The packaged `web.toml` is read
  from root's repository, not from the release. (The website itself cannot write the release at any time: its
  service sees `/opt` read-only, `ProtectSystem=strict`. Hard links to other users' files are also prevented
  by the kernel's `fs.protected_hardlinks`, on by default on Ubuntu and Debian.)
- The questions about games in play: before a deploy whose `rules_paths` differ from the live version, again
  just before the switch if none were in play at first (a build takes minutes), and before a `--rollback`
  whose target has other rules. The automatic return after a failed health check asks nothing.
- The website runs as its own user with no login, may write only the data folder, and listens on this machine
  only; Caddy is the one door from outside. Caddy keeps no request log, because the address of the game's
  live connection carries the player's seat token (see the comment in `Caddyfile.in`). Caddy's admin API is
  off (`admin off`): it listens on this machine with no password, and any program there (a build's included)
  could give Caddy a new configuration and send the site's traffic, tokens and all, elsewhere. (A unix socket
  only root could reach would do too, but its folder and mode would have to be kept right outside Caddy's own
  package; nothing here needs the API.) So `systemctl reload caddy` (which
  goes through that API) does not work: after a change to the Caddy file, `systemctl restart caddy`, as
  `install.sh` does (open games reconnect).
- With `web_server = "existing"` the Caddy already there is not touched: `install.sh` only writes the lines to
  add (`Caddyfile.site.in`). The website may then listen on a private IPv4 address instead of loopback
  (`render.py` refuses any other), because a container reaches the server only through Docker's address. Other
  containers on the server can reach it too: they could make up a visitor's address and so get round the
  limits on passcode attempts, which matters only if one of them is hostile. That Caddy's own settings (its
  admin API, its global `log` options) are its owner's. The service starts after Docker, whose address exists
  only then.
- Tests: `pytest tests/deploy`. The full run of `deploy.sh` against a pretend server (builds real releases,
  needs the network, about two minutes): `ARMADA_DEPLOY_E2E=1 pytest tests/deploy/test_deploy_run.py`.
  It runs as root and makes two throw-away users with `useradd`. The script has no test switch: the long
  run puts stand-ins for `systemctl`, `runuser`, `chown`, `install` and `id` first on its PATH (so it can play
  builds that misbehave); the short run stands in only for `systemctl` and deploys with the real users, a
  real build user and a process of that user's started outside the deploy, as a cron job could be.
