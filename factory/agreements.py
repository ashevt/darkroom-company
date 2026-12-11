"""Find accepted project decisions that can answer a PM's next discovery question."""

import json
import re
from urllib.parse import quote


def _terms(text):
    return {w for w in re.findall(r"[^\W_]+", text.casefold()) if len(w) > 2} - {
        "after",
        "already",
        "and",
        "are",
        "can",
        "for",
        "from",
        "have",
        "our",
        "that",
        "the",
        "their",
        "this",
        "user",
        "when",
        "where",
        "will",
        "with",
        "would",
    }


def prior_agreements(db, company, project, current_run, query):
    query_terms = _terms(query)
    if not query_terms:
        return []
    rows = db.execute(
        """SELECT d.id,d.run_id,d.kind,d.data FROM dr_decisions d JOIN dr_runs r ON d.run_id=r.id
         WHERE r.company=? AND r.project=? AND r.id!=? AND d.id=r.decision_id AND d.status='answered'
         AND d.answer='approve' AND d.kind IN ('scope','scope_change')
         AND NOT EXISTS (
             SELECT 1 FROM dr_runs newer JOIN dr_decisions replacement ON replacement.id=newer.decision_id
             WHERE newer.company=r.company AND newer.project=r.project
             AND newer.initiative_id=r.initiative_id AND newer.id!=r.id
             AND replacement.status='answered' AND replacement.answer='approve'
             AND (replacement.answered_at, replacement.rowid) > (d.answered_at, d.rowid)
         )
         ORDER BY d.answered_at DESC,d.rowid DESC""",
        (company, project, current_run),
    )
    matches = []
    for row in rows:
        data = json.loads(row["data"])
        scope = data.get("proposal", data)
        text = " ".join(str(scope.get(k, "")) for k in ("outcome", "conditions", "exclusions"))
        overlap = query_terms & _terms(text)
        if overlap:
            matches.append(
                (
                    len(overlap),
                    {
                        "id": row["id"],
                        "run_id": row["run_id"],
                        "outcome": str(scope.get("outcome", ""))[:350],
                        "conditions": str(scope.get("conditions", ""))[:350],
                        "exclusions": str(scope.get("exclusions", ""))[:200],
                        "url": "/#/"
                        + "/".join(
                            quote(v, safe="")
                            for v in (company, project, "initiative", row["run_id"], row["id"])
                        ),
                    },
                )
            )
    return [m[1] for m in sorted(matches, key=lambda m: -m[0])[:5]]
