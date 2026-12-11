# Example interview and acceptance

This is an illustration of the method. The first company and its production work remain the founder's choice.

The founder asks, “I want a minimal product where I upload the necessary tax documents and get a fully calculated tax return.”

## The first conversation

Keep the goal intact and explore what “full” means for this user. Which jurisdiction, tax year and taxpayer profile apply? Which documents are sufficient? Does the outcome include submission to the tax authority or completed forms for review? Which independently verified example will establish correctness? The founder and a domain expert answer these questions.

## A scope proposal

Choose one agreed taxpayer profile, one year, a synthetic input packet and all forms that profile needs. Pin the applicable official forms and instructions. Obtain a published or expert-verified reference with expected line values, rounding and totals. Agree separately on incomplete inputs and unsupported profiles. Acceptance should establish that the return is usable for its agreed purpose.

These are candidate product clauses for discussion.

| Candidate | Promise | Acceptance example |
| --- | --- | --- |
| TAX-1 | For the agreed profile and a complete packet, the user receives all required forms with calculated entries. | Given the reference packet and form revision, when the user generates the return, the form set and agreed lines match the independent reference. Covers TAX-1. |
| TAX-2 | If a required document is absent, the user sees what to add and the return is marked incomplete. | Given the same packet missing one required document, when the user requests the return, the result names that document and withholds ready status. Covers TAX-2. |

After agreement, Developer writes the executable examples in the product repository. Reviewer checks them on the candidate revision. The PM signs in to the preview with Google, uploads the synthetic packet, generates the forms and compares the relevant lines with the reference. The parent task records the URL, revision, observations and limits. A short recording can show the user journey. The independent reference establishes the numerical result.

## What this demonstrates for Darkroom

The founder states the business outcome, confirms its boundaries and can verify a calculated return from one link. The parent task retains the handoff history, scope decision and evidence. On failure, it identifies which example diverged and any next choice that belongs to the founder.
