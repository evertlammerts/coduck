"""The table of the writes of a review made on one machine with the commands and the routes a person uses, rules 369
and 370, which `tests/oracle/test_review_entries.py` makes: each case names the row of `landingcases.LANDINGS` it
stands for, by its name, from which the test reads what the row's rule answers and its words; the steps that make
the review what the row needs, in their order; and the write. The review is the one of the branch named as the
review of `landingcases.NAME` is, with `landingcases.DESCRIPTION` as its description, so that the words of a reason
are the row's with the ids the steps made in the place of the row's. Data alone: the test knows each step and each
write by its name.

The steps: done, the review marked done; thread, a thread on a line of the branch; suggestion, a thread whose
message suggests a change of that line; resolved, that thread resolved; applied, its suggestion applied; mark, a
message with the mark needs input; drafted reply, a reply drafted on the conversation; edit, a pending edit of a
file; withdrawn, that edit withdrawn; taken, that edit taken in by coduck review pull; described, the description
changed to `landingcases.NEW_DESCRIPTION`; note, a note; note changed, the note's text changed as the write changes it;
spec, a run specification; spec changed, its fields changed as the write changes them; release, a branch `release/1.5`
beside the review's; based, the review's base changed to it; labelled, the label slow; approved, an approval of what the
view gives; pushed, the branch pushed as git push leaves it; ready, the ready signal; moved, a commit on the review's
branch that no write recorded; named before, the review made one named before 1.5.0; other product, the product
`landingcases.OTHER_PRODUCT` on main; producted, the review's product changed to it; upstream, the branch's upstream set
to the branch of its own name on origin; replied, a reply of the author by coduck review reply.

Most writes are of the reviewer, by the server's routes; those named command are the author's, by coduck in the
review's worktree. A write may make more than the row's part, each an entry and a commit of its own: first names
the kinds of those it makes before the row's, as the remote a ready records first, and then those after it, as the
author's reply after the remote it records first. Where a request check of rule 373 refuses the write made now
before its row's rule judges it, as one of an approval on a done review, request holds the check's words, which
`tests/landingcases.py` gives too; the row's words stay those of a replay."""

from typing import NamedTuple

import landingcases as lc


class EntryCase(NamedTuple):
    row: str
    steps: tuple[str, ...]
    write: str
    kind: str | None = None
    first: tuple[str, ...] = ()
    then: tuple[str, ...] = ()
    request: str | None = None


def case(row: str, write: str, *steps: str, kind: str | None = None, first: tuple[str, ...] = (), then: tuple[str, ...] = (), request: str | None = None) -> EntryCase:
    """A case: the name of the row of landingcases.LANDINGS, the write and the steps before it; kind where the commit's
    subject word is not the row's, as the command's comment is for a thread; request where a request check refuses the
    write made now with words of its own."""
    return EntryCase(row, steps, write, kind, first, then, request)


SHOWED = ("description", "head", "base", "marks")

CASES = [
    # open
    case("an open of a review that does not exist lands", "command open"),
    # thread
    case("a thread on an open review lands", "thread"),
    case("a thread on an open review lands", "command comment", kind="comment"),
    case("a thread on a done review is held", "thread", "done"),
    case("a thread on a done review is held", "command comment", "done", kind="comment"),
    # reply
    case("a reply on an open review lands", "reply"),
    case("a reply on an open review lands", "command reply"),
    case("a reply on a done review lands", "reply", "done"),
    case("a reply to a resolved thread lands", "reply to the thread", "thread", "resolved"),
    # reply or thread with the mark needs input
    case("a reply with the mark on an open review lands", "reply marked"),
    case("a thread with the mark on an open review lands", "thread marked"),
    # resolve, reopen
    case("a resolve over the messages the thread holds lands", "resolve", "thread"),
    case("a reopen over the messages the thread holds lands", "reopen", "thread", "resolved"),
    case("a resolve on a done review is held", "resolve", "thread", "done"),
    case("a reopen on a done review is held", "reopen", "thread", "resolved", "done"),
    case("a resolve of a resolved thread is nothing", "resolve", "thread", "resolved"),
    case("a reopen of an open thread is nothing", "reopen", "thread"),
    case("a resolve of a resolved thread on a done review is nothing", "resolve", "thread", "resolved", "done"),
    # apply
    case("an apply of a suggestion not applied lands", "apply", "suggestion"),
    case("an apply of a suggestion applied already is nothing", "apply", "suggestion", "applied"),
    case("an apply on a done review is held", "apply", "suggestion", "done"),
    # edit
    case("an edit that replaces nothing lands", "edit"),
    case("an edit that replaces a pending edit lands", "edit replacing", "edit"),
    case("an edit that replaces an edit withdrawn meanwhile is held", "edit replacing", "edit", "withdrawn"),
    case("an edit on a done review is held", "edit", "done"),
    # withdraw
    case("a withdrawal of a pending edit lands", "withdraw", "edit"),
    case("a withdrawal of an edit withdrawn already is nothing", "withdraw", "edit", "withdrawn"),
    case("a withdrawal of an edit taken in meanwhile is held", "withdraw", "edit", "taken"),
    case("a withdrawal on a done review is held", "withdraw", "edit", "done"),
    # describe
    case("a describe over the description now lands", "describe"),
    case("a describe over the description now lands", "command describe"),
    case("a describe on a done review is held", "describe", "done"),
    case("a describe whose text is the description is nothing", "describe", "described"),
    # post
    case("a Post all with the verdict comment lands", "post comment", "drafted reply"),
    case("an approval over what the page showed lands", "approve"),
    case("an approval over another recorded head is held", "approve showing another head"),
    case("an approval over another description is held", "approve showing another description"),
    case("an approval over another base is held", "approve showing another base"),
    case("an approval that missed a mark needs input is held", "approve showing no mark", "mark"),
    case("an approval on a done review is held", "approve", "done", request=lc.DONE_NO_APPROVAL),
    case("an approval that sends nothing of what the page showed is held", "approve showing nothing"),
    *[case(f"an approval that sends what the page showed but its {left} is held", f"approve without its {left}") for left in SHOWED],
    case("a Post all on a done review is held", "post comment", "done"),
    # note
    case("a note added to an open review lands", "note"),
    case("a note added to a done review lands", "note", "done"),
    case("a note changed over the text it holds lands", "note change", "note"),
    case("a note of a done review changed over the text it holds lands", "note change", "note", "done"),
    case("a note changed already as the change leaves it is nothing", "note change", "note", "note changed"),
    case("a note removed lands", "note remove", "note"),
    # spec
    case("a run specification added lands", "spec"),
    case("a run specification added to a done review lands", "spec", "done"),
    case("a run specification changed over the fields it holds lands", "spec change", "spec"),
    case("a run specification already as the change leaves it is nothing", "spec change", "spec", "spec changed"),
    case("a run specification removed lands", "spec remove", "spec"),
    case("a run specification removed from a done review lands", "spec remove", "spec", "done"),
    # done
    case("a done on an open review lands", "done"),
    case("a done on a done review is nothing", "done", "done"),
    # pull
    case("a pull of a pending edit lands", "command pull", "edit"),
    # base
    case("a change of base over the span and the base now lands", "base", "release"),
    case("a change of base on a done review is held", "base", "release", "done"),
    case("a change to the base and merge base set already is nothing", "base", "release", "based"),
    # product
    case("a change of product over the product now lands", "product", "named before", "other product"),
    case("a change to the product set already is nothing", "product", "named before", "other product", "producted"),
    # labels
    case("a label added lands", "label"),
    case("a label taken out lands", "label out", "labelled"),
    case("labels on a done review land", "label", "done"),
    case("a label added already is nothing", "label", "labelled"),
    case("a label taken out already is nothing", "label out"),
    # ready
    case("a ready over the approval the review reads lands", "command ready", "approved", "pushed", first=("remote",)),
    case("a ready on a review that reads ready is nothing", "command ready", "approved", "pushed", "ready"),
    case("a ready on a done review is held", "command ready", "approved", "pushed", "done"),
    # head
    case("a head over the span and the base now lands", "head", "moved"),
    case("a head over a head recorded meanwhile is held", "head over another head", "moved"),
    case("a head over a base changed meanwhile is held", "head over another base", "moved"),
    case("a head on a done review is held", "head", "moved", "done"),
    case("a head and merge base recorded already are nothing", "head"),
    # remote
    case("a remote over none lands", "command reply", "upstream", then=("reply",)),
    case("a remote set already is nothing", "command reply", "upstream", "replied", then=("reply",)),
]
