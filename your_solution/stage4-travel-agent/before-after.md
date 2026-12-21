# Before and after: the Stage 1 failures

The single agent and the team planned the same two scenarios, s2 and s3. This table takes each failure from the [failure log](../stage1-single-agent/failure-log.md) and shows what the submitted plans say now.

| Stage 1 failure | Single agent | The team | What fixed it |
|---|---|---|---|
| **1. A wrong calculation hid a better option** (s2) | Rejected the flights because they cost "an additional 560 ILS". Took the bus, and the last day was empty | The group flies both ways. The last day has a shared lunch for everyone, and the flight home leaves at 19:30. Ran pays 2,300 ILS, and has 900 left under his cap for the meals that are not planned | Code calculates the price of every transport option for the whole trip |
| **2. The passport date was counted from the wrong day** (s2, s3) | s3: "until at least 21.6.2027". s2: 11 June | s3: 2027-06-25. s2: 2027-06-15. Both are correct | Code calculates the date (`destination_check`) |
| **3. A false fact about the restaurants** (s2) | "The other restaurants in Eilat have only meat dishes" | "All three restaurants are closed on Saturday." The plan also tells Noa that the meals of that day have to be arranged | Itinerary gets the opening hours for each date, and Control checks the reason |
| **4. Noa was told there was no other room arrangement** (s2) | Yael must sleep alone, because of Ran's budget | Noa shares a double with Dana in the quiet hotel, and nobody is alone in a hotel. Itai has the single room. The plan says that Ran or Yael could take it and pay the 240 ILS extra instead of Itai, that Noa could take it but would lose her quiet hotel, and why Dana cannot | Code calculates the room swaps and the cheapest division, and Control vetoes a plan that hides them |

## The price
The s2 plan went from 14,865 to 13,990 ILS, out of 17,500. The flights add 1,600 ILS, the rooms cost 2,280 less and the activities 195 less. The lower price is not free: three travelers sleep in a 2-star hostel instead of a 3-star hotel, and there is no jeep tour. The money that is left is for the meals that are not planned. The team also needs more model calls: the single agent made one for each scenario.

## What this does not prove
- **The model changed too.** Stage 1 used Claude Haiku 5.5, and the team uses Claude Sonnet 5.5. We did not run the single agent with the stronger model, so we cannot say how much of the improvement comes from the team.
- **One run of each.** Another run can be different.
- **The team makes mistakes of its own.** In our first full run it compared London unfairly, in the next one it hid a cheaper room division, then it left Noa alone in a hotel, sent Itai alone to bars, in Athens put Noa in a noisy hostel, left three travelers in a hostel while half of the budget was free, and then paid for a better hotel with money that was needed for food, and left Noa two days with only meals. We found all of them by checking the plans ourselves (see [flow.md](flow.md)).
