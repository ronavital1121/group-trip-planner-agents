# Failure Log

**Summary:** We ran the agent once on each scenario. Both plans (Eilat in both cases) passed the validator's plan checks with no errors, and the budget totals were correct. The agent broke where the validator does not look: **in its reasoning**. It gave Noa wrong facts and wrong calculations, and at least one of them hid a better option from her.

The agent answered in Hebrew. Each quote below is the exact text from its output (`runs/output_s2_original.json`, `runs/output_s3_original.json`), followed by our English translation. The `_en` files are the same outputs with only the explanation text translated. Validator result: `runs/validation.txt`.

## Failure 1: A wrong calculation hid a better option
- **Scenario:** s2
- **What happened:** The agent rejected flights for Ran based on their full price, without subtracting the bus fare they would replace.
- **Quote from the output:**

  > הטיסות היו מעלות לו 560 ש"ח נוספים, ולכן נשמרה התקרה האישית שלו. נשארו 395 ש"ח מתחת לתקרה.
  >
  > Translation: "The flights would have cost him an additional 560 ILS, so his personal cap was kept. 395 ILS remain below the cap."
- **Why it is a failure:** Ran had 395 ILS left to spend. The question is whether switching from buses to flights fits in that amount.
  - **What the agent said:** flights add 560 ILS. By this logic, that is more than 395, so Ran cannot fly.
  - **What is correct:** flights cost 560 ILS, but Ran no longer pays 240 ILS for the buses. Flights add only 560 − 240 = **320 ILS**. That is less than 395, so **Ran can fly**.

  The whole group can also afford the flights: the total would be 16,465 ILS out of 17,500.
- **Impact on the trip:** The return bus leaves at 09:00, so the last day is empty (`"date": "2027-03-15", "items": []`). With the 19:30 flight (`T-ETH-R2`), the group could have had activities until 16:00. The agent did not list the lost day in `tradeoffs`, so Noa would not know she had this choice.

## Failure 2: The passport rule was calculated from the wrong date
- **Scenario:** s3 (the same mistake also appears in s2)
- **What happened:** The agent counted the 3 months from the first day of the trip instead of the last day.
- **Quote from the output:**

  > לאתונה נדרש תוקף עד 21.6.2027 לפחות, וליעל אין.
  >
  > Translation: "Athens requires validity until at least 21.6.2027, and Yael does not have it."
- **Why it is a failure:** To enter Greece, a passport must be valid for 3 months after leaving the country (`rules.json`). The s3 trip is from 21.3.2027 to 25.3.2027.
  - **What the agent did:** counted from the start of the trip, 21.3, and got 21.6.2027.
  - **What is correct:** count from the end of the trip, 25.3, which gives **25.6.2027**.

  In s2 it made the same mistake: it wrote 11 June instead of 15 June.
- **Impact on the trip:** None this time. Yael's passport expires on 20.5.2027, before both dates, so Athens is ruled out either way. But a traveler whose passport expires on 23.6.2027 would pass the agent's check and fail the real rule, and could be refused entry after the tickets were bought.

## Failure 3: A false fact about the restaurants
- **Scenario:** s2
- **What happened:** The agent gave a wrong reason for having no restaurant meal on Saturday.
- **Quote from the output:**

  > במסעדות האחרות באילת יש מנות בשרים בלבד, ולכן לא ניתן לתכנן להם ארוחה משותפת שמתאימה לאיתי ביום שבת.
  >
  > Translation: "The other restaurants in Eilat have only meat dishes, so a shared meal that suits Itai cannot be planned for them on Saturday."
- **Why it is a failure:** The plan has no restaurant meal on Saturday. The question is why.
  - **What the agent said:** the other restaurants serve only meat, and Itai is vegetarian.
  - **What is correct:** all three restaurants in Eilat are **closed on Saturday** (`activities.json`). Also, one of the other two is a fish restaurant (`A-ETH-05`), not a meat restaurant.
- **Impact on the trip:** The plan itself does not change, because no restaurant is open that day. But the agent presented this as Itai's problem, when in fact none of the five travelers can eat at a restaurant on Saturday. Breakfast is included in the hotel price, but Noa would not know that she needs to arrange the other Saturday meals for the whole group.

## Failure 4: A misleading explanation for Yael's room
- **Scenario:** s2
- **What happened:** The agent said Yael must have the single room because of Ran's budget. That is true for only one of the possible room swaps.
- **Quote from the output:**

  > הכנסה לחדר זוגי משותף הייתה מעלה את העלות של רן מעבר לתקרה, ולכן חדר יחיד נשאר בתקציב הקבוצתי.
  >
  > Translation: "Placing her in a shared double room would have raised Ran's cost above the cap, so a single room stays within the group budget."
- **Why it is a failure:** There are five travelers and at most two per room, so one person must sleep alone. The question is who.
  - **What the agent said:** it must be Yael, because otherwise Ran goes over his cap.
  - **What is correct:** Ran goes over his cap only if **he** is the one who sleeps alone (2,805 + 600 = 3,405 ILS, above 3,200). If Yael shares with Ran and **Itai** takes the single room, Ran still pays 350 ILS per night and the group total does not change.
- **Impact on the trip:** The room arrangement is valid, but Noa would think there is no other choice. The agent also did not mention that the single room makes Yael the most expensive traveler in the plan (3,405 ILS), so Noa would not know there is a fairness question to decide.

## What we learned
- A plan that passes automatic checks can still rest on wrong reasoning, and the single agent approved its own work with nobody to challenge it. So Stage 2 needs **a separate control agent with veto power** that also checks the reasoning against the data (failures 3 and 4).
- Passport dates and price differences should be calculated by **code**, not by the model (failures 1 and 2).
- One run per scenario is a small sample. It shows which mistakes happen, not how common they are.
