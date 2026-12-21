# Flow

The order, the rounds and the stop conditions are code (`yourProjectCode/travel_agent.py`). All the messages go through the Travel Agent. The agents never talk to each other.

## The whole run

```mermaid
flowchart TD
    S[Scenario] --> C{Travel Agent, code:<br/>is any destination possible?}
    C -->|yes| F[Travel Agent sets<br/>the budget frame]
    F --> M[[Make one plan<br/>up to 3 rounds]]
    M -->|approved| V{Official checks pass?}
    V -->|yes| P[trip_plan: feasible<br/>+ a readable page for Noa]
    V -->|no| X[Error, nothing is saved]
    M -->|not approved| N[Stop, a human decides<br/>needs_human/scenario.json]

    C -->|no| L[Code lists what<br/>Noa could give up]
    L --> A[Travel Agent chooses<br/>2 or 3 options, with a frame for each]
    A --> MA[[Make one plan for each option<br/>up to 3 rounds each]]
    MA -->|2 or more approved| Q[Travel Agent writes<br/>one question for Noa]
    Q --> VI{Official checks pass?}
    VI -->|yes| I[trip_plan: infeasible<br/>+ alternatives + question<br/>+ a readable page for Noa]
    VI -->|no| X
    MA -->|fewer than 2 approved| N
```

## Make one plan

```mermaid
flowchart TD
    B[Budget frame] --> LO[Logistics:<br/>destination, transport, hotels, documents]
    LO --> C1{Control:<br/>rules and reasons}
    C1 -->|veto, new round| LO
    C1 -->|approve| U[Code updates the frame:<br/>unspent money goes to activities]
    U --> IT[Itinerary: activities]
    IT --> C2{Control:<br/>the full plan}
    C2 -->|veto, new round| R{Whose problem is it?}
    R -->|logistics| LO2[Logistics revises]
    R -->|itinerary| IT2[Itinerary revises]
    LO2 --> C2
    IT2 --> C2
    C2 -->|approve| E{Money left for a better<br/>hotel or transport?<br/>Asked once}
    E -->|no| OK[Approved plan]
    E -->|yes, new round| LO3[Logistics takes an upgrade,<br/>or says why not]
    LO3 --> IT3[Itinerary updates<br/>its explanations]
    IT3 --> C3{Control:<br/>the full plan}
    C3 -->|approve| OK
    C3 -->|veto| R3[Revise in the<br/>rounds that are left]
    R3 --> C3
    C3 -->|veto in round 3| KEEP[Go back to the plan<br/>that was approved before]
    C1 -->|veto in round 3| ST[Stop]
    C2 -->|veto in round 3| ST
```

The arrows show the order of the work. In practice each one passes through the Travel Agent. If one round has problems for both agents, both of them revise. If Logistics changes the destination, Itinerary plans the days again from the start.

The question about the money that is left is asked only once, and only if a round is left. Code lists the options, and each one already meets all the limits. It is not asked when the plan gives up the group budget, or needs a new passport whose price we do not know.

## What happened in the submitted run

| Scenario | Result | Messages | Vetoes | Highest round |
|---|---|---|---|---|
| s1 | Feasible, Eilat, 21,100 of 38,000 ILS | 11 | 0 | 1 |
| s2 | Feasible, Eilat, 13,990 of 17,500 ILS | 15 | 1 | 2 |
| s3 | Feasible, Eilat, 20,010 of 30,000 ILS | 11 | 0 | 1 |
| s4 | Infeasible, 3 alternatives and a question for Noa | 47 | 4 | 3 |

To see what the team changed compared with the single agent of Stage 1, read [before-after.md](before-after.md). The plans in simple words are in [outputs/for_noa](../outputs/for_noa/).

**Example, s2:** Itinerary planned days that left 3,150 ILS of the group budget, while the lunches and dinners that are not planned cost about 3,500 ILS. Code vetoed it (`meal_money`), and Itinerary planned cheaper days. Now 3,510 ILS is left, and the plan tells Noa what the meals cost.

**Example, s4, Eilat:** Logistics wrote that a better hotel for Itai, Ran and Yael is possible "only with the bus both ways". Control vetoed it: with flights it costs 11,200 ILS, within the budget and Ran's cap. Logistics corrected the reason.

Of the five vetoes, three came from code (money for meals) and two from Control (a false reason, and a cheaper division of the rooms that was not mentioned). None was about a hard rule. s1 and s3 had no veto, so the official validator shows a warning for them. We did not add a veto to the trace to make it look better.

**Runs that stopped.** While we worked on the last changes, two runs stopped after 3 rounds and saved the case for a human, as the flow above says, and one stopped with an error:
- s1, after we added the rule about company in activities: Control vetoed three false reasons, one in each round.
- s4, Athens, right after we added the facts about noisy hotels: Logistics needed all 3 rounds, so Itinerary had only one try, and it wrote that the bars cost 200 per night instead of 100.
- s4, before any plan: code required a lowest amount for the budget frame of each option, but did not tell the Travel Agent what it was. Its answer was too low twice, so nothing was saved. Now the amounts are in its facts (`least_frame`).

We did not change those plans by hand. We fixed the causes (see below) and ran the scenarios again. The stops show that the limit of 3 rounds works. They also show its cost: the 3 rounds are for the whole plan, so when one agent needs many tries, the other has fewer.

## Why Eilat in s1 and s3?
Athens is not possible in any scenario, because of Yael's passport. In s2 London is too expensive, so Eilat is the only option. In s1 and s3 London fits the budget too, so Eilat is a choice of the Logistics Agent, not a must.

In our first full run the agent explained this choice unfairly. It wrote that London's quiet hotel has too many steps for Dana, although Noa could sleep there and Dana in another hotel, exactly as the group is split in Eilat. Control had missed it, because every sentence was true. We fixed it in three places:
1. Code measures every possible destination in the same way (`destination_comparison`): the longest stay, and a quiet hotel for Noa.
2. Control vetoes a plan that hides this price, or that is unfair to another destination.
3. The plan tells Noa that this is a preference, and that she can choose London.

The agent still chose Eilat. We did not push it to any destination.

## A cheaper room division that we had missed
After the first submission we checked the plans again and found a mistake that the agents and the official validator had not caught. In s1, s2 and s3 the same hotels could be divided in a cheaper way, with Noa still in the quiet hotel. The s3 plan even told Noa that the only alternative was everyone in one hotel.

The cause was in our code: it compared only swaps of places between two people, and never a change of room types. Now code finds the cheapest division of the same hotels (`cheaper_rooms`), and Control vetoes a plan that does not mention it. Then we ran all four scenarios again.

## Notes that code adds to every plan
An external review of the plans then found two things that Noa was not told:
- Nobody asked the travelers who they want to share a room with. Now every plan says so, and lists other ways to share for the same group price.
- In s4, London fits the budget if one traveler stays home. The team had left this out on purpose, so as not to choose someone to leave behind, but Noa did not know about it. Now the question mentions it, without suggesting who.

We also added that the price of Yael's new passport is not included in the Athens plan.

A second external review found that the s2 plan did not say how long Itai, who is vegetarian, has no open restaurant: from Friday at 15:00 until Sunday at 12:00. Now code checks this in every plan and tells Noa.

The same review said that the question in s4 was hard to read. Now code opens Noa's page with a short question. It says next to the price of Athens that the new passport is not included, and shows how much of the extra cost of London cannot be avoided. The full question and the long lists of notes are still on the page, and open with a click.

Code writes these notes, like the notes about money, while the team runs. All of them are in the plans and the traces of the submitted run.

## Nobody alone in a hotel
In an earlier run, in s1, s2 and s3, Noa slept in the quiet hotel and was the only one of the group there. The plans said so, but this is a strange result for a trip of friends. The cause was in our code: it gave Logistics only the cheapest divisions of the rooms, and the cheapest one often leaves one person alone in a hotel.

We did not change the plans by hand. We gave the agents a second list of facts: the cheapest divisions where nobody is alone in a hotel. The prompts say that being alone in a hotel is a real disadvantage, that a lower price alone is not a good reason when the budget covers both, and that the plan must say what each choice costs. Then we ran all four scenarios again.

In the plans that we submit, nobody is alone in a hotel. When a cheaper division exists, the plan tells Noa about it and who would pay what.

**A false reason that we fixed at the same time.** In s4 the Travel Agent first wrote that London would put Ran over his personal cap. That was not true: his lowest cost in London is 4,165 of his 4,500. Control does not check the reasons that the Travel Agent gives for the options it did not choose, and the Travel Agent did not have the caps in its facts. Now it gets the lowest cost of every traveler with a cap (`personal_caps`), and its prompt says not to claim that an option breaks a limit unless the facts show it. All the plans that we submit were made after this fix.

## Nobody alone in an activity
Then we read the s1 plan again: Itai went out to bars on three evenings, every time as the only one of the group. Only Noa asked for quiet, so the others could join him. The cause was the prompt of Itinerary: it served each wish, but nothing said that a trip of friends is also about doing things together.

Now the prompt says that nobody should do an activity as the only one of the group when someone else can join: someone who is free at that time, can join it, has no wish against it, and stays within the money limits. One companion is enough. The plan has to say that the companion did not ask for it, so Noa can check with them. Our first try without "one companion is enough" sent all four others to the bars with Itai on all three evenings in s1 and in the Eilat plan of s4, so we added it and ran s1 and s4 again.

In the plans that we submit, two activities still have one traveler, and Noa is told about both. In s1 Noa goes to the spa alone on 11 March, while the others are on an activity of their own. In the Eilat option of s4 Itai goes out alone on 8 March, because a companion costs 90 ILS and only 65 ILS is left.

## A noisy hotel for Noa
No hotel in Athens is quiet. In one run Logistics put Noa in a single room in the hostel whose notes say "near the bars, noisy", although the same total price allowed her to share a room with Dana in the central hotel. The plan did not tell her, and Control did not see it.

The data has no "noisy" field, only notes. So code now reads the notes, and:
- gives Logistics the cheapest divisions in which Noa is not in a hotel noted as noisy (`cheapest_rooms_with_noa_not_in_a_noisy_hotel`), only where no hotel is quiet;
- gives Control the cheapest division that moves Noa out of a noisy hotel (`noa_out_of_a_noisy_hotel`), and adds it to the things that Noa must be told.

A line in the prompt alone was not enough. In the first run after it, Logistics put Noa in the noisy hostel again, because the room lists showed only one example for each set of hotels, and in that example Noa was in the hostel. Control vetoed it, this time because of the new fact. After Logistics got the list, Noa shares a room with Dana in the central hotel.

## Focused prompts
Every problem that we found had added a line to a prompt. The prompt of Logistics grew to about 1,200 words, and the reasons in the plans grew too. Longer reasons have more numbers, and more places for a small mistake that Control vetoes. That is how most of the stops above happened: not because of a bad plan, but because of a wrong number in a reason.

So we rewrote the prompts of Logistics and Itinerary with one structure: the input, the hard rules, how to choose, what Noa must be told, and how to write. Logistics got an order of priorities (the hard rules, then the travelers' wishes and company, then the use of the days, then the price). The many separate rules about what to disclose became one pattern: the issue, the decision, the best other option with its price, and why. Each reason should be one or two sentences, and a word like "all", "only" or a number of evenings must be counted in the plan first. Then we ran all four scenarios again.

## Money that was left, and people in a hostel
In an earlier version, s1 used less than half of the group budget, while Itai, Ran and Yael slept in a 2-star hostel and Noa and Dana in a 4-star hotel. The budget is a limit and not a target, so money that is left is not a mistake. But nobody in the team had asked if it could buy something better, because Logistics chooses the hotels before anyone knows what the activities cost.

We changed this in two places:
- After a plan is approved, code calculates which better hotels or transport the money that is left can pay for (`upgrades`), and Logistics is asked once. It may refuse, but it has to say why. If Control does not approve the changed plan, the team goes back to the approved one.
- The question above needs a free round, and in one run s1 and s3 had none left. So now Logistics also compares one good hotel for everyone with the cheaper split in its first proposal.

In s1 and s3 everyone is now in the quiet 4-star hotel, and Noa is told that the split would save 3,480 ILS. In s2, and in the two s4 options for five travelers, three travelers are in the hostel, because the money is needed for food. The next section explains why.

Noa has the single room in s1 and s3, and pays 600 ILS more for it than for a shared room. The plans say that any of the five can take it.

## Money for food
In the version before this one, the s2 plan used the money that was left for a 3-star hotel. Then 90 ILS was left for the group and 40 ILS for Ran, under his cap of 3,200. But five lunches and dinners of each traveler were not planned, and a meal in a restaurant costs 140 ILS. The plan met all the limits on paper, and Ran would have gone over his cap by eating. Two of the alternatives in s4 had the same problem.

Now code calculates what the meals that are not planned cost (`meal_money`), at the price of the cheapest restaurant that suits each traveler. This is our estimate. The data does not say who pays for those meals.
- The budget frame keeps this money before anything is booked.
- Control vetoes a plan that spends it, for the group or for a traveler with a cap. An upgrade is offered only from what is free after it.
- Every plan tells Noa what these meals cost, and if the money that is left covers them.
- If even the cheapest trip cannot pay for all the meals, as in Athens for five, nothing is vetoed, and Noa is told how much is missing: about 1,640 ILS.

The price of this change: in s2 Itai, Ran and Yael are back in the hostel, and nobody goes on the jeep tour. We think that this is better than a plan that leaves no money for food.

We changed two more things in the same runs:
- **Companions.** Dana, Ran and Yael went to bars in s3 and the plan did not say that they had not asked for it. Now Control vetoes a plan that does not say so, and the prompt asks for a different companion each evening.
- **A frame that was too tight.** In the first run with this change, the frame of s2 was 20 ILS too low for flights both ways, so the group took a bus and lost half a day. Now code sets a lowest amount that pays for full days and company, if the budget allows it (`fair_logistics_cost`).

What is still not perfect: in Athens without Yael, Itai and Ran are in the noisy hostel although the budget covers the better hotel for everyone. The plan says that this is a preference, and gives the price of the other choice: 1,040 ILS more.

## Explanations that fit the final plan
- **Old numbers.** When Logistics changed the hotels after the days were planned, the reasons of Itinerary still had the old amounts, and Control vetoed the whole upgrade. Now Itinerary updates its explanations after every such change.
- **Wishes.** In one run Noa was in activities that are not quiet, only to keep someone company. Now code marks each activity that goes against her wish, and Noa has to be told if she is in one.
- **Internal names.** Some explanations used names from our code, such as `against_wish_of`. Now code returns such a text to the agent before anyone else sees it.
- **A contradiction in s4.** The Eilat option said that Athens is not possible, while Athens was option 2, with a new passport. Now Logistics gets only the facts of the destination that it plans, and code returns a text that writes about another one. This changes only the alternatives.

## Empty days and the same restaurant every day
Then we read the s1 plan as Noa would. She had two days with only a shared lunch, Dana had one, and all the shared meals were in the same vegetarian restaurant. The cause was our own prompt, not a limit of the trip: it said never to repeat an activity, and to eat together every day. In Eilat only three activities are quiet, so after three days nothing was left for Noa.

We first tried a rule that asks Itinerary to balance the days and to start later after a night out. It did not help, because the data has only five daytime activities in Eilat, so we went back to the version before it.

Then we changed the prompt of Itinerary:
- **A second visit.** New activities come first. If a traveler still has a day with only meals, they may do one activity that suits them a second time, never a third, and preferably with someone. Code adds every second visit to the things Noa must be told (`must_disclose`), with its date and price, and that she can leave it out.
- **Split meals.** One or two meals of the trip may be in two restaurants at the same time, so the others can try the fish or the grill. Itai, who is vegetarian, always eats with a companion, a different one each time.
- **An order for the money.** When the money is short: the meals first, then activities for everyone together, then nightlife for Itai with one companion, then activities for a part of the group, and only then second visits and split meals. Without this order, the first run of s2 split the group and left everyone with only lunch on the last day.

The first runs also showed two problems in the checks:
- In s2, a plan said that Noa did not join the spa and the cruise, although she did. Control did not catch it. Now code gives Control every activity of each traveler (`who_does_what`), and the prompt asks it to check each claim about who joins what. In a test on that plan Control caught the sentence in 2 of 4 tries, against 0 before, so it is better, not perfect.
- **A reason that becomes false later.** Logistics writes its reasons before the days are planned, and Control checks them again after. "Ran has 2,425 ILS left" was true before the activities and false after them. In s4 such vetoes used up the 3 rounds, and Athens for five did not get an approved plan. Now Logistics says what an amount is left after ("after transport and the hotel, and before meals and activities"), and Control gets those amounts too (`cost_before_meals_and_activities`).

In the plans that we submit, nobody has a day with only meals in s1 and s3, and every split meal has a companion for Itai. When the money is short, as in s2 and s4, some days still have only meals, and the plans say why.

## Known limits of the submitted plans
We found these by reading the final plans. We did not fix them, because a fix needs a new run of the agents, and we do not edit the outputs by hand.
- **The early flight to Eilat is not used well.** In s2, s3 and the Eilat option of s4, the group pays 800 ILS more than the bus to be free from 08:55 instead of 13:30, but the first activity is at 17:00. Noa is told that the bus is cheaper, but not that the first day would work with it too. Control did not catch it.
- **The missing food money in Athens for five is easy to miss.** About 1,640 ILS is missing for the meals that are not planned. The notes of the option say so, but the question to Noa says only that 760 ILS is left.
- **The London comparison is not complete.** The pages of s1 and s3 say that Noa has a quiet hotel in London, but not that she would be there alone, while the others stay in a cheaper hotel.
