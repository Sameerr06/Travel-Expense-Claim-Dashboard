# Screen journey

Sketch: see journey-sketch.jpg in this folder. The same routes are written out below.

Normal route: List -> "New claim" -> Create form -> Submit -> Detail page (status "Submitted"). The reviewer opens the same claim from their review queue, approves or rejects it, and stays on the Detail page, where the new history entry appears.

Failed save: the user stays on the Create form. Everything they typed is still in the fields, and a message appears beside the field that failed (for example, "Amount must be a number"). Nothing is saved until the form passes.

Recovery: the user fixes the field and submits again, then lands on the Detail page. If a claim ID doesn't exist, the page says "Claim not found" and links back to the List.

| Screen | Actor and entry point | Fields and primary action | Next screen / failure recovery |
| --- | --- | --- | --- |
| List | Employee sees their own claims. Finance reviewer sees the review queue. Filter by status (Submitted, Approved, Rejected). | Claim ID, trip, category, amount, status. Primary action: open a claim, or "New claim" for employees. | Opens the Detail page. If there are no claims, it shows "No claims yet" with a New claim link. |
| Create or edit | Employee, from "New claim" on the List or "Edit" on a claim they own. | Trip, category, amount, date, description, receipt upload. Primary action: Submit. | Success goes to the Detail page. On failure the form stays open with the typed values kept and a field message shown. |
| Detail and history | Both roles, by opening a claim from the List. | Claim data, receipt, and the history of decisions. The employee sees Edit on their own claim, but only while its status is Submitted. The reviewer sees Approve, Reject and a comment box, but not on a claim they submitted themselves. | After a decision the page stays here and shows the new history entry. If approval is blocked, a message explains why and the status stays the same. |

Revision or evidence link: https://github.com/MIIH2027/zeai-mih2026-sameer/tree/Project-Implementation/docs/evidence