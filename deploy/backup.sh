#!/usr/bin/env bash
# Backs up CoDuck's state repository, for a timer to run: one git bundle, FOLDER/state/state.bundle, of its branch
# main and every ref under refs/coduck/, its reviews and the comments on its issues and projects, from which a fetch
# restores them all. A clone holds no review, so no clone is bundled, and no coduck command is needed. Without a state
# repository there is nothing to back up, which is no failure; a failure is said on standard error, with exit 1.
#
# Usage: backup.sh FOLDER
set -u -o pipefail

if (($# != 1)); then
    echo "usage: ${0##*/} FOLDER" >&2
    exit 2
fi
state=${XDG_STATE_HOME:-$HOME/.local/state}/coduck/state.git
folder=$1
[[ $folder == /* ]] || folder=$PWD/$folder
bundle=$folder/state/state.bundle
if [[ ! -e $state ]]; then
    echo "nothing to back up: there is no state repository at $state"
    exit 0
fi
if ! mkdir -p "$folder/state"; then
    echo "FAILED: cannot write bundles into $folder" >&2
    exit 1
fi
# GIT_DIR keeps git from taking a repo around the state folder for the state repository; git replaces the bundle only
# once it is whole. The refs under refs/coduck/ go beside main by git's long option glob, the one form in which git
# bundle takes every ref under a prefix, none while there are none.
if ! GIT_DIR=$state git bundle create -q "$bundle" refs/heads/main --glob=refs/coduck < /dev/null; then
    echo "FAILED bundle of the state repository $state" >&2
    exit 1
fi
# The refs are counted in the bundle written, not in the repository, which another writer may move meanwhile.
heads=$(git bundle list-heads "$bundle" < /dev/null)
# A review named before 1.5.0 is under refs/coduck/reviews/ and one named by its branch under refs/coduck/branches/.
reviews=$(grep -cE ' refs/coduck/(reviews|branches)/' <<< "$heads")
comments=$(grep -c ' refs/coduck/comments/' <<< "$heads")
held=()
if ((reviews == 1)); then
    held+=("its 1 review")
elif ((reviews > 1)); then
    held+=("its $reviews reviews")
fi
if ((comments == 1)); then
    held+=("its 1 ref of comments")
elif ((comments > 1)); then
    held+=("its $comments refs of comments")
fi
case ${#held[@]} in
    0) echo "wrote main of the state repository to $bundle" ;;
    1) echo "wrote main of the state repository and ${held[0]} to $bundle" ;;
    *) echo "wrote main of the state repository, ${held[0]} and ${held[1]} to $bundle" ;;
esac
