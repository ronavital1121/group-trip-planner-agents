# Before and after: the Stage 1 failures

The single agent and the team planned the same two scenarios, s2 and s3. This table takes each failure from the [failure log](../stage1-single-agent/failure-log.md) and shows what the submitted plans say now.

| Stage 1 failure | Single agent | The team | What fixed it |
|---|---|---|---|
| **1. A wrong calculation hid a better option** (s2) | Rejected the flights because they cost "an additional 560 ILS". Took the bus, and the last day was empty | The group flies both ways. The last day has a shared lunch for everyone, and the flight home leaves at 19:30. Ran pays 2,610 ILS, under his cap of 3,200 | Code calculates the price of every transport option for the whole trip |
| **2. The passport date was counted from the wrong day** (s2, s3) | s3: "until at least 21.6.2027". s2: 11 June | s3: 2027-06-25. s2: 2027-06-15. Both are correct | Code calculates the date (`destination_check`) |
| **3. A false fact about the restaurants** (s2) | "The other restaurants in Eilat have only meat dishes" | "A-ETH-05, A-ETH-06 and A-ETH-09 are all closed on 2027-03-13" (the Saturday) | Itinerary gets the opening hours for each date, and Control checks the reason |
| **4. Noa was told there was no other room arrangement** (s2) | Yael must sleep alone, because of Ran's budget | Noa shares a double with Dana in the quiet hotel, and nobody is alone in a hotel. Itai has the single room. The plan says that Noa, Ran or Yael could take it for the same group price, what each change would mean, and what Ran would have left for activities | Code calculates the room swaps and the cheapest division, and Control vetoes a plan that hides them |

## The price
The s2 plan went from 14,865 to 15,270 ILS, out of 17,500. The flights add 1,600 ILS and the activities 1,085, and the rooms cost 2,280 less. The team also needs more model calls: the single agent made one for each scenario.

## What this does not prove
- **The model changed too.** Stage 1 used Claude Haiku 5.5, and the team uses Claude Sonnet 5.5. We did not run the single agent with the stronger model, so we cannot say how much of the improvement comes from the team.
- **One run of each.** Another run can be different.
- **The team makes mistakes of its own.** In our first full run it compared London unfairly, in the next one it hid a cheaper room division, then it left Noa alone in a hotel, sent Itai alone to bars, and in Athens put Noa in a noisy hostel. We found all of them by checking the plans ourselves (see [flow.md](flow.md)).
