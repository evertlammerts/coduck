# Concepts

CoDuck keeps four kinds of things: products, projects, issues and reviews. This page says what each one is and how
they relate.

There are no other kinds, and CoDuck prescribes no way of working beyond these four. How you divide your work among
them is yours to choose; [Managing work](managing-work.md) shows some ways.

```mermaid
flowchart TD
    project["Project<br>a unit of work, with a brief and a board"]
    issue["Issue<br>something to do or decide"]
    review["Review<br>a branch offered for review"]
    product["Product<br>a piece of software"]
    project ==>|is about| product
    issue ==>|is about| product
    review ==>|is for| product
    project ==>|names on its board| issue
    issue ==>|has as children| issue
    issue ==>|is blocked by| issue
    project ==>|holds| review
    issue ==>|holds| review
```

## Product

A product is a piece of software that work is about: an application, a library, a service. It has a title, a text,
and usually an origin, the address of the git repository that holds its code.

Every project, every issue and every review is about exactly one product. That is what a product is for: it lets you
see the issues, the projects and the reviews of one piece of software together. A product is not work. It has no
state and it never ends; it is there for as long as the software is.

You make a product once for each piece of software. After that, CoDuck finds the product of a review by itself: a
review is opened in a clone of the code, and its product is the one whose origin is a remote of that clone.

A product can offer labels, the words its issues, projects and reviews are offered first when you label them.

## Project

A project is a unit of work on a product that you want to describe and follow as a whole, such as a feature or a
migration. It has:

- **A brief**, its text: what the work is for and what it covers, in Markdown.
- **A board**: the list of the project's issues, in an order you choose. Each issue shows its children under it.
- **A state**, open or closed, which you set by hand. Closing a project changes none of its issues.
- **Labels**, and **the reviews** it holds.

A project is about one product, but its board can list any issue and it can hold any review, also one of another
product. Such an issue or review stays one of its own product.

## Issue

An issue is something to do or decide about a product: a defect, a feature, a question, a step of a larger piece of
work. It has:

- **A state**, one of seven. Five are open: `inbox`, reported and not looked at yet; `proposed`, written as a part of
  planned work and not accepted yet; `todo`; `in progress`; and `paused`. Two are closed: `complete` and `cancelled`.
- **Labels**, any words, for filtering.
- **Children**: the issues that are a part of it, in an order you choose. A child is an issue as any other, with its
  own state, text and children.
- **Blocked by**: the issues it waits for. An issue shows as blocked while one of those is open.
- **Pull requests** and **reviews**: the changes that do its work.

An issue stands by itself: it needs no project and no parent. It can also stand on several boards, and be a child of
several issues.

The inbox is every issue in the state `inbox`, of every product.

## Review

A review is a branch of a product's code, offered for review against a base branch. The reviewer reads its changes in
the page, comments on lines, edits Markdown files and the description, suggests changes and approves. The author,
usually an agent, answers and takes the reviewer's edits in with the command.

An open review needs input, is approved, or is ready, which is approved with nothing more in flight. A review is
marked done once its work has landed or is dropped. CoDuck does not merge: merging the branch, pushing it or opening
a pull request for it is yours to do, as without CoDuck.

A review is named by its product and its branch, as `1-lantern:accent-search`. A branch of a product has at most one
open review; once that one is done, the next review of the branch gets a round in its name, as
`1-lantern:accent-search:2`.

An issue or a project can hold reviews. That is how the work to do and the change that does it stay together: the
issue lists its reviews, and the project lists those it holds and those of the issues on its board.

## What they share

- **A name.** A product, a project and an issue are named by an id and the words of their first title, as
  `5-search-misses-notes-with-accents`. The name never changes. Where a command takes a name, the id alone, `5`, or
  the words alone will do.
- **Text in Markdown**, with pictures and files you attach. In a review, the description and the Markdown files of
  the branch also draw diagrams and hold blocks of SQL and Python that run.
- **Comments.** An issue, a project and a review take comments in threads: on the whole of it, or on a passage of its
  text, and in a review also on lines of the code.
- **Labels.**
- **Who and when.** Each shows who made it and who changed it last. The page writes under your name. A command writes
  under the name its session gives with `-n`, so that you can tell your agents apart, and under one shared name
  without it.

## Where it is kept

They all live in one git repository of CoDuck's own, the state repository, in a folder of your machine. A product,
a project and an issue are each a Markdown file there, and a review is kept beside them. The code under review stays
in your own clones: a review reads it there, and nothing of a review is kept in a clone.

The page and the command are two ways into that one repository. What you do in the page, an agent can do with the
command, and each sees what the other did within a second. When you give the state repository a remote, the server
pushes every change there and brings in what your other machines pushed, once each of them has joined it.

## What CoDuck leaves to you

CoDuck keeps what you write and relates it as you say. It reads no state from another thing: a closed project may
name open issues, and a complete issue may have open children. Whether a piece of work is one issue, an issue with
children, or a project with a board is your choice, and you can change it later: an issue can be given children,
put on a board, or made a child of another issue at any time.

[Managing work](managing-work.md) shows how these fit together in practice.
