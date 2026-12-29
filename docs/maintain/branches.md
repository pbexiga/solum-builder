# Branches and versions

Two versions are worked on at once until 2.0 is out (D-528).

| Branch | What it is | What goes in |
|---|---|---|
| `main` | Version 1, always fit to release. What people clone and what 1.x releases are tagged on. | Fixes and small additions to version 1. |
| `v2` | The next version, unfinished. Started from `main`. | All work for 2.0, and `main` after each change to it. |

Changes go one way, from `main` into `v2`. `v2` is never merged into `main` before the 2.0 release.

## Which branch does my change start from?

- **A fix or a small change to the released app:** a branch off `main`, its pull request into `main`. Then bring `main` into `v2` (below).
- **Work for 2.0:** a branch off `v2`, its pull request into `v2`. GitHub offers `main` as the target of every new pull request: change it, or `gh pr create --base v2`.
- **Not sure:** if people should get it before 2.0, it's for `main`.

Name a branch for what it does (`engine`, `branches-doc`). Every change goes in by a pull request, to either branch, so the history says what came in and why. No tests run on GitHub for a pull request: run `make check` and `make accept` before opening it. On a branch off `v2`, `make accept LAYOUT_BASE=v2` compares with `v2`, not `main`, when it says whether `make layout` is due.

## Merging

| Pull request | Merge with |
|---|---|
| A change into `main` or `v2` | **Squash and merge**: one commit for each pull request |
| `main` into `v2`, and `v2` into `main` at the 2.0 release | **Create a merge commit**, never a squash: after a squash git no longer knows what it has merged, and the next time offers the same changes again as conflicts |

**Bringing `main` into `v2`**, after each pull request merged into `main`, so the two never drift far apart:

    git fetch origin
    git switch -c main-into-v2 origin/v2
    git merge origin/main
    make check
    git push -u origin main-into-v2
    gh pr create --base v2 --title "main into v2"

**A fix made on `v2` that version 1 needs too:** copy its commit with `git cherry-pick -x <commit>` onto a branch off `main`, and open a pull request into `main`. When `main` next goes into `v2`, git usually sees the two are the same; if it reports a conflict, keep `v2`'s.

**The repository's settings behind this:** merge commits are allowed (Settings → General), and the rules *protect main* and *protect v2* (Settings → Rules) each ask for a pull request and signed commits, block deletions and force pushes, and allow squash and merge commits. GitHub can't tell which kind a pull request should get, so check the button before clicking.

## Keeping the two apart

- **Version number.** `__version__` on `v2` is `2.0.0-dev`, so Help → About, exports and the Mac app's `.dmg` say which one it is. A `-dev` build is offered 2.0.0 once it is published, never a 1.x. In a merge of `main` into `v2`, keep `v2`'s.
- **Decision numbers.** Each version has its own thousand (D-528): on `main` the next is D-529 and so on up to D-999, on `v2` they start at D-1001. So the same number never means two things. All go at the bottom of `DECISIONS.md`; a merge that conflicts there keeps both sides' entries.
- **File formats.** The circuit schema's number changes on `v2` only. A 1.x release that must change it needs a decision first on how `v2` reads both. (Schema 54 was one, D-530: `v2` was still on 53, so it took the same 54 from `main`.)
- **Your circuits.** A circuit saved by a version with a newer format doesn't open in an older one. Once `v2` changes the format, run it on a data folder of its own, with a copy of your circuits.

## Going back and forth

`git switch main` and `git switch v2` change the folder you're in; commit or stash first. To have both at once, give the other a folder of its own:

    git worktree add ../solum-builder-v2 v2

A released version is its tag: `git switch --detach v1.7.2`. A tag doesn't move, so it's for looking and building, not for fixing.

## Releasing

Every release follows [Releasing a version](release.md).

- **1.x**, while `v2` is under way: from `main`, as always.
- **2.0:**
  1. Bring `main` into `v2` a last time. Set `__version__` to `2.0.0` there, by a pull request.
  2. Make the branch `v1` from `main` and push it: version 1's home from now on.
  3. Open the pull request `v2` into `main` and merge it with **Create a merge commit**. Squashed, all of 2.0 would be one commit.
  4. Tag `v2.0.0` on `main`. Delete the branch `v2` and its ruleset.
- **After 2.0** there is one line of work again, on `main`. A fix version 1 still needs goes into `v1` by a pull request and is tagged there. Read release.md for what it would do to `latest` first: publishing a 1.x release after 2.0 must not make it the one people are offered. This page is then due an update.
