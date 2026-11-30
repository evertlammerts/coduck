#!/usr/bin/env bash
# Backs up the reviews of every repo registered with CoDuck, for a timer to run. Each repo gets one git bundle of its
# review refs, FOLDER/<repo>.bundle, from which a fetch restores its reviews; when ARCHIVE names an archive
# repository by its URL or path, coduck push then sends the repo's reviews there, with git's own credentials. A repo
# missing from its registered path is skipped, and its last bundle stays in FOLDER. A failure is said on standard
# error and the next repo goes on; the script exits 1 at the end when anything failed. With no repo registered yet
# there is nothing to back up, which is no failure.
#
# Usage: backup.sh FOLDER [ARCHIVE]
set -u -o pipefail

if (($# < 1 || $# > 2)); then
    echo "usage: ${0##*/} FOLDER [ARCHIVE]" >&2
    exit 2
fi
coduck=$HOME/.local/bin/coduck
repos=${XDG_STATE_HOME:-$HOME/.local/state}/coduck/repos
folder=$1
archive=${2:-}
# Each coduck command runs in a repo's git directory, so a relative path is made absolute first.
[[ $folder == /* ]] || folder=$PWD/$folder
if [[ -d $archive && $archive != /* ]]; then
    archive=$PWD/$archive
fi
if ! mkdir -p "$folder"; then
    echo "FAILED: cannot write bundles into $folder" >&2
    exit 1
fi
if [[ ! -x $coduck ]]; then
    echo "FAILED: there is no coduck command at $coduck" >&2
    exit 1
fi
# CoDuck rewrites the list under an exclusive lock, so it is read whole under a shared one, and the lock is let go
# before any bundle is made.
if [[ ! -f $repos ]]; then
    echo "nothing to back up: no repo is registered in $repos"
    exit 0
fi
if ! registered=$(flock -s "$repos" cat "$repos"); then
    echo "FAILED: cannot read the list of registered repos, $repos" >&2
    exit 1
fi
failed=0
while IFS= read -r git_dir; do
    [[ -n $git_dir ]] || continue
    # A repo is named after its main worktree, the folder above its .git, as CoDuck names it.
    name=${git_dir%/.git}
    name=${name##*/}
    if [[ ! -d $git_dir ]]; then
        echo "skip $name: $git_dir is missing"
        continue
    fi
    # The loop's standard input is the list, which no command inside it may read.
    if ! (cd "$git_dir" && "$coduck" bundle "$folder/$name.bundle" < /dev/null); then
        echo "FAILED bundle of $name" >&2
        failed=1
    fi
    [[ -n $archive ]] || continue
    # A push that hangs on the network would hold up the other repos.
    if ! (cd "$git_dir" && timeout -k 30 300 "$coduck" push "$archive" < /dev/null); then
        echo "FAILED push of $name to $archive" >&2
        failed=1
    fi
done <<< "$registered"
exit "$failed"
