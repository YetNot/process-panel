# Implementation

The git and pull request flow around `/implement` and `/implement-spec`. The skills build the code; this file adds what they leave out: the branch, the review loop, the pull request, the merge and the cleanup.

## Start

Start only on my command that names an issue number: a ticket for `/implement`, a spec for `/implement-spec`. A bare issue number from me means `/implement` on that ticket. When the command has no number, ask for one.

## Steps

1. **Branch.** Create your own branch from the latest `origin/main`: `git fetch origin`, then `git switch -c <n>-<slug> origin/main`. Under `/implement-spec` this branch is the integration branch.
2. **Build** with the skill. Put the issue number in every commit subject, e.g. `Add stop action (#12)`; under `/implement-spec`, the number of the ticket the commit serves. When the change has no seam a test can reach (styles, page wording), build it without `/tdd` and say so in the pull request. Done when the work is built and committed, and the working tree is clean.
3. **Review** with `/code-review`, fixed point `main`.
4. **Fix** every confirmed finding, commit, and run `/code-review` again on the touched code. Done when the latest review raises no confirmed finding. A nit you fix after that clean review needs no further round; list it in the pull request.
5. **Open the pull request**: one per ticket under `/implement`; one per spec under `/implement-spec`, closing the spec and all its tickets. Write the body with `/pr`, and add a section on what the review found and how each finding was resolved. Report the link and stop.
6. **Merge** under **Merging pull requests** in `AGENTS.md`: when I return, read the pull request comments for my approval.
7. **Clean up** after the merge: check every ticket the pull request covered and close any still open (see **Close** in `issue-tracker.md`). `Closes #<n>` closes a ticket on merge only when the pull request targets the repo's default branch, which `main` may not be. Then delete your local and remote branches and your worktrees.

## Ask me

Stop and ask when the work needs a new significant decision: one the spec, the tickets and the ADRs leave open, and that is costly to reverse, such as a new dependency, a changed interface, or a departure from an ADR. Continue with the rest of the work only where the answer cannot change it.
