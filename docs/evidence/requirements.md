# Requirements

Rule for this project: a finance reviewer can approve a claim only if a receipt is attached, the amount is within the limit for its category, and the reviewer is not the person who submitted the claim. Rejecting a claim needs a comment but skips these checks. Only approval runs them.

Category limits are kept in a policy table. Meals is Rs 1500. The other categories get their limits when the policy table is built.

Fields the decision depends on: amount, category, category limit, receipt attached (yes/no), claim owner, reviewer, and current status.

| ID | Type | Requirement | Observable check |
| --- | --- | --- | --- |
| F1 | Functional | An employee can create a claim with a trip, category, amount, date, description and receipt. | After saving, the claim appears in the employee's list as "Submitted" and opens by its ID in a new tab. |
| F2 | Functional | A finance reviewer can approve or reject a Submitted claim and add a comment. | The status changes, and the claim's history shows one new entry with the reviewer's name, decision and time. |
| F3 | Functional | The system blocks approval when the receipt is missing, the amount is over the category limit, or the reviewer owns the claim. | One of three messages appears: "Receipt required", "Amount exceeds the Meals limit of Rs 1500", or "You cannot approve your own claim". The status stays the same and no history entry is added. |
| Q1 | Quality | The claim form can be used with the keyboard alone, with a label on every field and an error message next to any invalid field. | I can tab through every field, submit with Enter, and see a message beside a field I left invalid. |
| Q2 | Quality | Claims and their history are still there after a page refresh or a server restart. | I restart the server, reopen claim C-101 by its ID, and its data and history are unchanged. |

Boundary: the Meals limit is Rs 1500. A claim of Rs 1500 can be approved. A claim of Rs 1501 must be blocked, because 1501 is the first amount over the limit.

What must stay unchanged when approval is blocked: the claim's status stays "Submitted", the number of history entries stays the same, and the amount and receipt are not touched.

Revision or evidence link: https://github.com/MIIH2027/zeai-mih2026-sameer/tree/Project-Implementation/docs/evidence