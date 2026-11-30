# Project scope

Track: Travel & Expense Review System
Main record: Expense claim (each claim belongs to a trip)

Right now, travel expenses get sorted out informally. Nobody checks that a receipt exists, nobody checks the amount against the category limit, and a reviewer could even approve their own claim. There is also no record of who decided what.

The first release fixes this for one simple flow. An employee submits a claim with a receipt, and a finance reviewer approves or rejects it. The system checks the policy before approving, and every decision is saved in the claim's history.

| Role | Job story | Visible outcome |
| --- | --- | --- |
| Employee | After a trip, I want to submit a Rs1,200 Meals claim with my receipt, so I can get my money back. | Claim C-101 shows up in my list as "Submitted", and I can open it by its ID in a new tab. |
| Finance reviewer | When I open claim C-101, I want to see the amount, the category limit and the receipt, so I only approve claims that follow policy. | The status changes to Approved or Rejected, and the history shows one entry with my name, my decision and the time. |

Revision or evidence link: https://github.com/MIIH2027/zeai-mih2026-sameer/tree/Project-Implementation/docs/evidence