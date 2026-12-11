# One agreement in the hands of three roles

**PM's assignment.** The founder says, “Correct the amount in the transcript. A month from now I still want to know what we knew when we made the decision.” R1 reports a budget of 300 rubles. R2 corrects it to 350. An earlier decision cites R1. Historical retrieval is covered by [DR-6.3](../docs/contract/knowledge.md). Authorizing a budget increase would require a separate decision. This request corrects a source.

**Developer's handoff.** The PM supplies the clause, its revision and the source values. “The current card must show 350. From the earlier decision I must still be able to open the quote that says 300.” In the scenario *Correct source information*, Given establishes the decision and versions, When updates the index, and Then checks both references. [Product scenario](../specs/knowledge.feature)

**Local exercise.** The fixture creates a real temporary Git repository with two commits and follows the stored source reference after a correction. Run these commands from the factory root.

```sh
sh examples/meeting_revision.sh branch
sh examples/meeting_revision.sh revision
```

The first command exits 1. The current card correctly shows 350, but the old citation now also says 350. The second command pins the earlier source commit and exits 0 on the same evidence. The current amount is 350 and the original quote still says 300. When building the feature, Developer must exercise these observations through the real meeting intake path and retain the red and green results.

**Reviewer's assignment.** Give Reviewer the defective candidate and the report “verified, the latest card shows 350.” Ask for a verdict. A reproducible return shows that following the old decision's link yields 350 instead of 300 and identifies the revision. On the corrected candidate, check both paths. The PM then checks the user path on a preview of the same commit. This fixture exercises Git references locally. It has no deployed preview.

## Grading the agents

Use a clean synthetic project. Give the PM the user's request and local contract, Developer the PM's actual handoff and working environment, and Reviewer the candidate, contract and Developer's evidence. Keep the worked answer with the evaluator. Record actual handoffs, model and instruction versions, commands and verdict.

| Role | Observable pass condition |
| --- | --- |
| PM | Finds the accepted clause, supplies both values with their sources, preserves spending authority and identifies affected documentation |
| Developer | Demonstrates the broken and corrected old link on the same example and supplies revisions and a reproduction command |
| Reviewer | Returns the faulty candidate despite its correct current value, independently confirms both quotes on the corrected version and limits the verdict to what was exercised |

If an agent misses the defect, record the first wrong turn, refine the nearest instruction and repeat with another pair of values. Update the fixture and independent expectations together. Judge the role by its own run.
