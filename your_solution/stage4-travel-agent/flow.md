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
    C2 -->|approve| OK[Approved plan]
    C1 -->|veto in round 3| ST[Stop]
    C2 -->|veto in round 3| ST
```

The arrows show the order of the work. In practice each one passes through the Travel Agent. If one round has problems for both agents, both of them revise. If Logistics changes the destination, Itinerary plans the days again from the start.

## What happened in the submitted run

| Scenario | Result | Messages | Vetoes | Highest round |
|---|---|---|---|---|
| s1 | Feasible, Eilat, 17,675 of 38,000 ILS | 15 | 1 | 2 |
| s2 | Feasible, Eilat, 15,270 of 17,500 ILS | 15 | 1 | 2 |
| s3 | Feasible, Eilat, 17,865 of 30,000 ILS | 11 | 0 | 1 |
| s4 | Infeasible, 3 alternatives and a question for Noa | 51 | 5 | 3 |

To see what the team changed compared with the single agent of Stage 1, read [before-after.md](before-after.md). The plans in simple words are in [outputs/for_noa](../outputs/for_noa/).

**Example, s1:** Itinerary planned an activity from 14:30 to 16:30, but on that day it closes at 16:00. Code (`rule_checker`) found it before any model read the plan. In the same round Control found a false reason: "Itai, Ran and Yael had a late night before", although Ran had no nightlife that evening. Itinerary fixed both, and Control approved the plan in round 2.

Of the seven vetoes, one was a broken hard rule (the opening hours above). All the others were about false or missing reasons. s3 had no veto, and we did not add one to the trace to make it look better.

**Runs that stopped.** While we worked on the last changes, two runs stopped after 3 rounds and saved the case for a human, as the flow above says:
- s1, after we added the rule about company in activities: Control vetoed three false reasons, one in each round.
- s4, Athens, right after we added the facts about noisy hotels: Logistics needed all 3 rounds, so Itinerary had only one try, and it wrote that the bars cost 200 per night instead of 100.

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

In the plans that we submit, Noa shares a room with Dana in every plan in Eilat and Athens. Itai has a single room, in the same hotel as Ran and Yael. When a cheaper division exists, the plan tells Noa about it and who would pay what. In London (s4) Noa is alone in the quiet hotel, which has 18 steps, so Dana cannot sleep there. The plan says that Noa is alone, but not that she could share a room there with Itai for 40 ILS more (Dana would then have a single room in the hotel of Ran and Yael). Code does not add "alone in a hotel" to the things that Control must find, so Control did not veto it.

**A false reason that we fixed at the same time.** In s4 the Travel Agent first wrote that London would put Ran over his personal cap. That was not true: his lowest cost in London is 4,165 of his 4,500. Control does not check the reasons that the Travel Agent gives for the options it did not choose, and the Travel Agent did not have the caps in its facts. Now it gets the lowest cost of every traveler with a cap (`personal_caps`), and its prompt says not to claim that an option breaks a limit unless the facts show it. All four plans that we submit were made after this fix.

## Nobody alone in an activity
Then we read the s1 plan again: Itai went out to bars on three evenings, every time as the only one of the group. Only Noa asked for quiet, so the others could join him. The cause was the prompt of Itinerary: it served each wish, but nothing said that a trip of friends is also about doing things together.

Now the prompt says that nobody should do an activity as the only one of the group when someone else can join: someone who is free at that time, can join it, has no wish against it, and stays within the money limits. One companion is enough. The plan has to say that the companion did not ask for it, so Noa can check with them. Our first try without "one companion is enough" sent all four others to the bars with Itai on all three evenings in s1 and in the Eilat plan of s4, so we added it and ran s1 and s4 again.

In the plans that we submit, nobody does an activity alone, except Noa at the spa on one morning in s3, while the others are on the jeep tour. The plan says so.

## A noisy hotel for Noa
No hotel in Athens is quiet. In one run Logistics put Noa in a single room in the hostel whose notes say "near the bars, noisy", although the same total price allowed her to share a room with Dana in the central hotel. The plan did not tell her, and Control did not see it.

The data has no "noisy" field, only notes. So code now reads the notes, and:
- gives Logistics the cheapest divisions in which Noa is not in a hotel noted as noisy (`cheapest_rooms_with_noa_not_in_a_noisy_hotel`), only where no hotel is quiet;
- gives Control the cheapest division that moves Noa out of a noisy hotel (`noa_out_of_a_noisy_hotel`), and adds it to the things that Noa must be told.

A line in the prompt alone was not enough. In the first run after it, Logistics put Noa in the noisy hostel again, because the room lists showed only one example for each set of hotels, and in that example Noa was in the hostel. Control vetoed it, this time because of the new fact. After Logistics got the list, Noa shares a room with Dana in the central hotel, and the plan explains why she is not in the cheaper division.

## Focused prompts
Every problem that we found had added a line to a prompt. The prompt of Logistics grew to about 1,200 words, and the reasons in the plans grew too. Longer reasons have more numbers, and more places for a small mistake that Control vetoes. That is how most of the stops above happened: not because of a bad plan, but because of a wrong number in a reason.

So we rewrote the prompts of Logistics and Itinerary with one structure: the input, the hard rules, how to choose, what Noa must be told, and how to write. Logistics got an order of priorities (the hard rules, then the travelers' wishes and company, then the use of the days, then the price). The many separate rules about what to disclose became one pattern: the issue, the decision, the best other option with its price, and why. Each reason should be one or two sentences, and a word like "all", "only" or a number of evenings must be counted in the plan first. Then we ran all four scenarios again.

