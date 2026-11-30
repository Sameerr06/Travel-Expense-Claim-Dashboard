# Peer review notes

Date: (30.11.2026)

My peer wasn't free today, so I had all five files read cold by Claude, as if it knew nothing about the project, and asked it to point out every place where it would have to guess. It found seven. I've fixed all of them.

1. Scope says every claim belongs to a trip, but the form had no Trip field. I added Trip to the form in journeys.md and to F1 in requirements.md.
2. I only gave a limit for Meals. I added a line saying the other category limits will sit in a policy table and Meals is Rs 1500.
3. F3 said "a clear message" without saying what it is. It now spells out the three messages: "Receipt required", "Amount exceeds the Meals limit of Rs 1500" and "You cannot approve your own claim".
4. Nobody could tell when the Edit button shows. It now appears only while the claim is Submitted.
5. The self-approval case said the Approve button "may be hidden", which can't be tested. It now says the button is hidden on your own claim, and calling approve directly through the API returns 403.
6. The accepted case never mentioned the Rs 1500 limit, only the boundary case did. I added it to the Given column.
7. The malformed-input case said "fills the other fields correctly" without values. It now lists them: Meals, date 2026-11-28, description "Lunch", receipt attached.

One question came up that I hadn't answered: can a reviewer reject a claim that has no receipt? I decided yes. Reject needs a comment but skips the policy checks, and only Approve runs them. This is now written in requirements.md.

I also switched everything to the same currency spelling.

Still to do: a classmate reads one case aloud so I can see if anything else is unclear. I'll update this note when that's done.