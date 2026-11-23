# Lines for ~/projects/agent-setup/work/clouddesktop/backup/agent-data-backup, to go before its last line, the one
# that reports "done". They use the script's own work folder, log and put_file, so they do not run on their own.
#
# Every repo registered with redline gets one git bundle of its review refs, uploaded as redline/<repo>.bundle; a
# fetch from it restores the repo's reviews. Then redline push sends the repo's reviews to the archive below, with
# git's own credentials. A repo missing from its registered path is skipped, and its last bundle stays in the bucket
# and its reviews in the archive. A failed bundle or push is logged and the next repo goes on. The store is
# registered with the system-manager session, which runs this timer.
redline_archive=git@github.com:evertlammerts/redline-reviews.git
redline=$HOME/.local/bin/redline
redline_repos=${XDG_STATE_HOME:-$HOME/.local/state}/redline/repos
# redline rewrites the list under an exclusive lock, so it is read whole under a shared one, and the lock is let go
# before any bundle is made.
if [[ ! -x $redline || ! -f $redline_repos ]]; then
    say "skip redline: $redline or $redline_repos is missing"
elif ! registered=$(flock -s "$redline_repos" cat "$redline_repos"); then
    say "FAILED redline: could not read $redline_repos"; failed=1
else
    mkdir -p "$work/redline"
    while IFS= read -r git_dir; do
        [[ -n $git_dir ]] || continue
        # A repo is named after its main worktree, the folder above its .git, as redline names it.
        name=${git_dir%/.git}
        name=${name##*/}
        if [[ ! -d $git_dir ]]; then
            say "skip redline/$name.bundle: $git_dir is missing"
            continue
        fi
        if (cd "$git_dir" && "$redline" bundle "$work/redline/$name.bundle") >> "$log" 2>&1; then
            put_file "$work/redline/$name.bundle" redline
        else
            say "FAILED redline/$name.bundle: redline bundle (nothing uploaded)"; failed=1
        fi
        # A push that hangs on the network would hold up the rest of the backup.
        if ! (cd "$git_dir" && timeout -k 30 300 "$redline" push "$redline_archive") >> "$log" 2>&1; then
            say "FAILED redline push of $name to $redline_archive"; failed=1
        fi
    done <<< "$registered"
fi
