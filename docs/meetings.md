# Give the PM a meeting transcript

Select the project, attach a `.txt` or `.md` file or paste the transcript, and ask the PM to save the meeting. This authorizes one run. The active project determines the destination. In an unbound chat the PM asks for the project before writing.

| Project location | Contents |
| --- | --- |
| `knowledge/01_capture/meetings/` | Original text with provenance, receipt date and meeting date when known. An amended transcript gets a new revision linked to its predecessor |
| `knowledge/02_index/cards/` | One current, clearly titled meeting card with a short summary and links to an immutable source revision. Cite the timestamp or paragraph for each material conclusion |

The PM adds a route from the nearest guide. A Developer can read one conclusion and open the cited passage. Receiving the same meeting version again reuses the card. If only some members may read the transcript, keep the original in authorized storage. Put only repository-safe material and links in Git. Return a restricted source link through a channel available to its audience. If there is no suitable destination, tell the sender before copying.

## Write the card

Lead with what the team can use. Include populated sections for existing decisions, new proposals, open questions and explicit assignments. Cite the clause or Decisions record for an accepted decision and the speaker's words for a proposal or assignment. Record owners and dates when someone actually named them. Preserve conflicting statements with both citations.

Suppose the contract promises CSV and a participant suggests PDF. Link CSV to the accepted rule and record PDF as a proposal. If the current release needs a format choice, find or open one Decisions card with options and consequences. A suggestion can stay in the backlog without starting Developer.

Open **Add transcript** on the initiative to keep its source, card, publication status and accepted Git revision together. A corrected transcript retains the earlier version. A decision owner can cite an exact source revision and see the date it was used. Search and the current card follow the correction, while the earlier decision keeps its original reference. A passage that explicitly names a format under discussion can attach evidence to the existing choice.

The API stores the source and publication request together on the project's private disk. A supervisor opens the Git review with the assigned repository identity. The source shows **Awaiting merge** until the supervisor finds the immutable card on the accepted branch. A lost provider reply leads back to the same review branch. After repeated failure the owner can restore access and retry the existing capture. Team members with narrower access see only the summary approved for them. Project-visible terminal delivery summaries follow the same publication path.

The PM owns this path in the first version. Later delegation of file processing can preserve the same user entry point and receipt. [Knowledge contract](contract/knowledge.md) · [Acceptance examples](../specs/knowledge.feature)
