#!/usr/bin/env bash
# Backs up the reviews of every repo registered with CoDuck, and CoDuck's state repository, for a timer to run. Each
# repo gets one git bundle of its review refs, FOLDER/<repo>.bundle, from which a fetch restores its reviews; when
# ARCHIVE names an archive repository by its URL or path, coduck push then sends the repo's reviews there, with git's
# own credentials. A repo missing from its registered path is skipped, and its last bundle stays in FOLDER. The state
# repository, where it exists, gets FOLDER/state/state.bundle, of its branch main and the refs of the comments on its
# issues and projects. A failure is said on standard error and the next repo goes on; the script exits 1 at the end
# when anything failed. With no repo registered yet and no state repository there is nothing to back up, which is no
# failure.
#
# Usage: backup.sh FOLDER [ARCHIVE]
set -u -o pipefail

if (($# < 1 || $# > 2)); then
    echo "usage: ${0##*/} FOLDER [ARCHIVE]" >&2
    exit 2
fi
coduck=$HOME/.local/bin/coduck
repos=${XDG_STATE_HOME:-$HOME/.local/state}/coduck/repos
state=${XDG_STATE_HOME:-$HOME/.local/state}/coduck/state.git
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
failed=0
if [[ -e $state ]]; then
    # The bundle has a folder of its own, where no bundle of a registered repo, FOLDER/<repo>.bundle, can go. GIT_DIR
    # keeps git from taking a repo around the state folder for the state repository; git replaces the bundle only once
    # it is whole. The comments on issues and projects go beside main by git's long option glob, the one form in which
    # git bundle takes every ref under a prefix, none while there are no comments.
    if mkdir -p "$folder/state" && GIT_DIR=$state git bundle create -q "$folder/state/state.bundle" refs/heads/main --glob=refs/coduck/comments < /dev/null; then
        # The refs are counted in the bundle written, not in the repository, which another writer may move meanwhile.
        comments=$(git bundle list-heads "$folder/state/state.bundle" < /dev/null | grep -c ' refs/coduck/comments/')
        if ((comments == 0)); then
            echo "wrote main of the state repository to $folder/state/state.bundle"
        elif ((comments == 1)); then
            echo "wrote main of the state repository and its 1 ref of comments to $folder/state/state.bundle"
        else
            echo "wrote main of the state repository and its $comments refs of comments to $folder/state/state.bundle"
        fi
    else
        echo "FAILED bundle of the state repository $state" >&2
        failed=1
    fi
fi
# CoDuck rewrites the list under an exclusive lock, so it is read whole under a shared one, and the lock is let go
# before any bundle is made.
if [[ ! -f $repos ]]; then
    [[ -e $state ]] || echo "nothing to back up: no repo is registered in $repos, and there is no state repository at $state"
    exit "$failed"
fi
if ! registered=$(flock -s "$repos" cat "$repos"); then
    echo "FAILED: cannot read the list of registered repos, $repos" >&2
    exit 1
fi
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
