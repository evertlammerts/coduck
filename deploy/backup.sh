# Lines for ~/projects/agent-setup/work/clouddesktop/backup/agent-data-backup, to go before its last line, the one
# that reports "done". They use the script's own work folder, log and put_file, so they do not run on their own.
#
# Every repo registered with CoDuck gets one git bundle of its review refs, uploaded as coduck/<repo>.bundle; a
# fetch from it restores the repo's reviews. Then coduck push sends the repo's reviews to the archive below, with
# git's own credentials. A repo missing from its registered path is skipped, and its last bundle stays in the bucket
# and its reviews in the archive. A failed bundle or push is logged and the next repo goes on. The store is
# registered with the system-manager session, which runs this timer. The archive below is an example: put the URL
# of your own archive repository in its place.
coduck_archive=git@example.com:you/coduck-reviews.git
coduck=$HOME/.local/bin/coduck
coduck_repos=${XDG_STATE_HOME:-$HOME/.local/state}/coduck/repos
# CoDuck rewrites the list under an exclusive lock, so it is read whole under a shared one, and the lock is let go
# before any bundle is made.
if [[ ! -x $coduck || ! -f $coduck_repos ]]; then
    say "skip coduck: $coduck or $coduck_repos is missing"
elif ! registered=$(flock -s "$coduck_repos" cat "$coduck_repos"); then
    say "FAILED coduck: could not read $coduck_repos"; failed=1
else
    mkdir -p "$work/coduck"
    while IFS= read -r git_dir; do
        [[ -n $git_dir ]] || continue
        # A repo is named after its main worktree, the folder above its .git, as CoDuck names it.
        name=${git_dir%/.git}
        name=${name##*/}
        if [[ ! -d $git_dir ]]; then
            say "skip coduck/$name.bundle: $git_dir is missing"
            continue
        fi
        if (cd "$git_dir" && "$coduck" bundle "$work/coduck/$name.bundle") >> "$log" 2>&1; then
            put_file "$work/coduck/$name.bundle" coduck
        else
            say "FAILED coduck/$name.bundle: coduck bundle (nothing uploaded)"; failed=1
        fi
        # A push that hangs on the network would hold up the rest of the backup.
        if ! (cd "$git_dir" && timeout -k 30 300 "$coduck" push "$coduck_archive") >> "$log" 2>&1; then
            say "FAILED coduck push of $name to $coduck_archive"; failed=1
        fi
    done <<< "$registered"
fi
