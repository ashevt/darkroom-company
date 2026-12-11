# What we actually implemented

The audit covers application revision 6354988 before the decision to use one Paperclip interface. The public architecture guide follows the current release. This entry preserves the evidence behind the change.

## Where the second interface came from

The first supervisor created Paperclip records as a projection. Later we made the native board the operator's home, but kept a second portal for guests and setup. That left two ways to invite people, start work and answer decisions. We also maintained a process adapter and an independent ledger because a native process run could initially report an unknown price. The founder chose native companies, membership and a single human interface. Keep the evidence and spending guards while replacing the duplicate navigation.

## Did the method survive implementation?

We compared the [course materials](../control_center/01_capture/course_sources.md), especially the specification boundary in unit 02 and working memory in unit 05, with Git history and a recorded delivery.

| Practice | Evidence | Limit |
| --- | --- | --- |
| Agree on vocabulary and clauses before coding | The platform's [initial contract](https://github.com/ashevt/darkroom-company/commit/f877b90) and [membership revision](https://github.com/ashevt/darkroom-company/commit/eb2966a) precede [implementation](https://github.com/ashevt/darkroom-company/commit/33b9895). | Later commits f1a1f65 and 6354988 package scenarios and code together. The latter also changed DR-3.4 and DR-4.4. Commit order cannot establish a failing baseline for each change. The static preview exception in b37514d lacked a corresponding business scenario. |
| One observable action and direct coverage | [Checker](../specs/check.py) compiles official Gherkin, checks clause references and requires one When. The [runner](../specs/acceptance.py) executes bound steps with fresh state. | A tag proves traceability, not completeness. Some scenarios replace providers. The implementation uses Python and SQLite with checkpoints and events. We have no proof of full state reconstruction by replay. |
| Use the smallest relevant context | Root and local AGENTS.md guides, [project lookup](../factory/context_guides.py) and [adoption notes](../control_center/03_apply/practice.md) follow the course's navigation principles. | Retrieval is bounded lexical matching. It can miss a synonym. The shared Control Center records references to the private teaching materials. It does not contain their original bytes. |
| Check before and after the change | Saved worker checkpoints for the receipt task show the sequence below. | One positive example cannot establish this discipline across every project. |
| Turn friction into a regression | Two tests reproduced malformed clause IDs and an evidence digest that ignored Markdown contracts. Both passed after [the runner correction](https://github.com/ashevt/darkroom-company/commit/0639415). | Earlier archived reports retain their original format. |

## One delivery, two kinds of specification

The receipt example recorded the contract at revision 26b6ad4a69. Against the prior source c9d59a7bad the download failed. The candidate at 7ce07f6979 passed the Developer check, independent review and deployed check. All three used HTTP link and byte verification. We did not count them as three interactive browser sessions.

The product change contained a Markdown clause, a tagged feature, a JSON example, navigation updates and the actual assets. [Dispatch](../factory/dispatch.py) runs the approved structured example. The JSON file mirrors that input. It does not reparse the saved feature. [Feature generation](../factory/knowledge.py) collapses whitespace and clips the scenario title. This lost the CSV line breaks in the readable Then, while the executable expectation preserved exact bytes. The scenario also assumes the new link is visible in Given. A cleaner example starts from the receipt page and separately checks link visibility and the original download.

The next improvement should preserve literal examples and verify that the committed files reproduce the accepted behavior in a clean checkout. The platform suite already executes Gherkin bindings. The product team still needs this separate guarantee.
