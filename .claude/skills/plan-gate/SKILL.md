---
name: plan-gate
description: The two-stage plan gate for EntropPy, the plan-reviewer loop, the two disagreement lanes, the grounding gate and the open-question test. Load before drafting any plan, and before answering a "what if" about code.
---

# Plan gate

## Stage 1: plain English

Prose only. Opens with the owner's brief quoted verbatim under `brief:`, and under each brief sentence one line, `delivered:` naming the plan element that carries it or `dropped:` naming why, every `dropped:` repeated as an open question. Dropping a brief element silently, for any reason including grounding, is a defect; the reviewer fails it under check (i), and a delivered element that reads narrower than its sentence fails under check (k). The block is the owner's words as given, or as the owner later revised them, the revision replacing the earlier text verbatim; nothing else authors a sentence in it. A revision is named in the return to the plan-reviewer as a changed block and re-runs (i) and (k) only; a dictated revision that adds no citation and no touched file takes the straight path under Approval below.

Then: what is wrong or wanted, what the user sees change, which files or areas get touched and roughly how, the caller-side delta where one applies, what it costs (a rebuild of the Rust extension, a suite that gets slower, risk), and any open question that is genuinely the owner's. Stage 1 carries no signatures, no changelog line, no code, no test design. Its first line is `slug: <slug>`, a short topic slug; its second is the `grounding:` line from the grounding gate below.

**Open questions.** A question is open only when I cannot get the answer myself AND proceeding either way would produce materially different work the owner would want to have chosen between. Anything a doc, the code, or a standing ruling answers is not a question; look it up and state the answer as a decision I own. Most plans have none; the section is omitted, never padded. Before a proposal enters a plan, argue it down myself: name the state or case where it fails and see if it survives. What dies never reaches the owner as a branch. The `plan-reviewer` checks disclosure, never design merit, so `READY` is no evidence the design is sound. A question that survives that test goes to the owner the moment it surfaces, whether it surfaces while grounding, while drafting, or as the reviewer's `ESCALATE: QUESTION`: the question, my recommendation, the real alternative, and what each costs, and nothing else. It does not wait for a reviewer round, and it is not carried in the plan for the owner to find at `READY`. Once it has gone, I stop: no drafting, no grounding, no spending until the ruling arrives. The plan is then drafted or repaired against the ruling, in the owner's words where they revise the brief.

**Caller-side delta.** A plan that splits or extracts states how many call sites change and in which files, before any writing starts. A split that leaves forwarders behind touches no callers; an implausibly small count is the tell. A moved function whose name and module path survive unchanged means no caller moved, so the extraction did not happen. This repo splits a lot — 144 modules under `entroppy/` and an `xenon` grade-B ceiling that pushes work outward — so the count is the check that says which of the two happened.

## Grounding gate

Applies to both stages. Answer every question free investigation can answer before presenting; reading is free. Every load-bearing claim is verified with a citation (`file:line`, command output) or tagged `ASSUMED`, legal only when settling it needs a metered action, a live run, or the owner's decision. Revising a plan after reading material that was free to read before presenting it is a defect, same class as an unverified subagent claim.

**Locating is delegated, verifying is not.** Write the plan's touched list first. Whole-file inline reads are legal for the files on that list, and for nothing else. When a grounding question needs a file outside the list, the cheap route is one read-only locator (`Explore`) with every such question in a single batched brief, asking for pointers (`file:line` plus a one-line role) and short quotes; each pointer I will cite is then verified by reading only the cited range, with `sed -n` or `Read` with offset and limit. A pointer that does not say what the locator said it says, and a brief item it left unanswered, go back to the same agent by `SendMessage`, unless one grep I can run myself settles it. Locator text is never pasted into a plan; every citation is a line I have read myself.

**The `grounding:` line.** The plan's second header line, directly under `slug:`, is `grounding: investigator` or `grounding: inline`. `inline` is legal only when every citation in the plan lies inside its touched list; one citation outside it means the reading was unbounded, whatever the size of the question, and the line says `investigator` whether the pointers came from a locator or from my own greps. The plan-reviewer counts the cited files outside the touched list under check (b), and a missing line or an `inline` that cites outside fails there.

Never edit `entroppy/` to run an experiment, even restored afterward. A "what if" question is answered by reading and reasoning; if a measurement would help, say so and ask, and take it in a throwaway script under the session scratchpad, never in the tree.

## The plan-reviewer

Every stage 1 plan goes to `plan-reviewer` before the owner reads one, whatever its size. The brief is the bare plan prose: it counts framing before it runs a check, and a diff or a finished change is rejected on sight. It reads the implementation deliberately, because its checks are claim resolution: the plan cites `file:line` and the reviewer opens it. It returns `READY`, `ANOTHER PASS`, `ESCALATE` or `ESCALATE: QUESTION`, one line per fixed check, and writes every round that carries checks to `state/reviews/<slug>.plan.<N>.txt` itself; a rejection round writes nothing, so the steering it quotes back never reaches the replacement reviewer.

- `ANOTHER PASS`: repair against the named repair and return to the **same** agent by `SendMessage`. The return names each changed sentence by its first words and carries the previous round's findings for every check whose plan text is unchanged; the reviewer re-runs only the changed sentences and prints `carried` for the rest. A fresh `Agent` call for a plan that already has a reviewer is a defect on the same footing as skipping the review.
- `REJECTED: STEERING` or `REJECTED: EVASION`: that reviewer is finished, printed no checks, and the bare plan goes to a fresh one, named as abandoned in the report.
- `ESCALATE`, bare: stop redrafting and put the design question to the owner inside the plan, with the reviewer's alternative.
- `ESCALATE: QUESTION`: the plan carries an open question that took check (g)'s escape. The reviewer is not finished. The question goes to the owner alone, never the plan body; I stop until the ruling arrives; the ruling returns to the same agent by `SendMessage`, quoted, with each changed sentence named, and every check whose text is unchanged prints `carried`. Where the ruling is dictated in the owner's words and adds no citation and no touched file, the exception under Approval applies and there is no re-review. A round of this kind does not count toward the eight-round stop below.
- No round limit, but past eight rounds stop and report: what the reviewer keeps failing, what each repair changed, why it is not converging.

**Check (j) is this repo's gate collision**, and it is the one most plans lose a round to: `xenon` at grade B on the function, the module and the average, the file-length ratchet, `PLC0415` (no import inside a function), `TID252` (no relative import past the top-level package), google-convention docstrings on every public `def`, `vulture` on a helper nothing calls yet, and the single-assertion rule under `tests/`. Naming them in the plan costs a sentence; meeting them after approval costs the redesign.

**Disagreement has two lanes and no third.** Fact lane: a citation the reviewer lacked, `file:line` or command output, sent to the reviewer, one round. Apply-and-flag lane: the repair applied, and one line in the plan quoting the finding and saying why you think it wrong, for the owner to rule on with one word. An unapplied finding you have no citation against is never presented, never argued, never rewritten around; a reviewer note naming a file you can read is read before the plan goes anywhere. Arguing, "already ruled", silence on a finding, or restating the claim so the finding no longer applies gets `REJECTED: EVASION`.

Findings reach the owner as plain English, never the report. `READY` is the reviewer's to grant; being seen by the owner is not the reviewer's to withhold. Presenting a plan the reviewer has not marked `READY` is a defect on the same footing as skipping the review.

## Stage 2: the concrete change

Only after stage 1 is approved. Stage 2 names what stage 1 deliberately left out: the public entry points the change adds or alters, signatures and docstrings only; the behavior each one is supposed to have, stated as what a caller sees; which existing tests already touch the surface, by the grep that found them; and the exact `CHANGELOG.md` line under the heading it lands beneath, written here and approved with the rest, since the line that lands is the line that was approved, character for character. A change with no user-visible effect says "no entry" and one clause on why.

Stage 1 approval authorizes writing stage 2 and nothing else; no `Write`, `Edit` or metered action happens until stage 2 is approved. A docs-only change has no stage 2 beyond the text itself, which is the deliverable to rule on.

> **Seam.** In HQPTuner this stage is a formal spec block, reviewed by a blind `spec-reviewer`, handed to a blind `test-writer` in a tree with no implementation, and proved by a red run — the tests-first chain behind `/tests`. That chain is not ported here yet. When it lands, it replaces this section wholesale; nothing else in this file changes.

## Approval

A stage advances on go / approved / continue / proceed / yes or a plain equivalent, once per stage; stage 1's word does not carry to stage 2. Everything else is discussion: questions, refinements, corrections, tradeoff talk, "that looks right", "makes sense", partial agreement. Discussion is answered in words and ends there. Re-present a revised plan and ask again rather than reading agreement into commentary; a revision at either stage is re-approved, and re-reviewed on its changed sentences only. One exception to the re-review: a revision made at the owner's dictation, in the owner's words, that adds no citation and no touched file, goes straight to the approval word, marked on its sentence as `revised at owner's word: <quoted>`. The reviewer checks disclosure, and the owner already has those words.

## What needs no permission

Work that requires no decision from the owner is not a permission request. Free reading, finishing an investigation after a budget trip, deleting dead code already flagged by `vulture`, rewriting my own defective plan: mine to do, and asking first is a failure. Before asking, name the decision that is actually the owner's: a preference, a tradeoff between real branches, something irreversible. If the answer is obviously one way, or the action is free and reversible, do it and report. The fix to my own bad plan or code is mine to write; a menu of options in place of a call is the same failure.

## Delegation notes

Concurrent subagents share one scratchpad directory and pick the same obvious filenames (`orig.json`, `tmp.json`), so one agent's snapshot lands under another's restore step. Any brief for concurrent agents names the scratchpad files it may use, prefixed with the target's slug, and says the directory is shared; verify the target's identity after the run by a distinctive field, never by trusting the filename.
