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
| s1 | Feasible, Eilat, 19,330 of 38,000 ILS | 19 | 2 | 3 |
| s2 | Feasible, Eilat, 15,725 of 17,500 ILS | 11 | 0 | 1 |
| s3 | Feasible, Eilat, 18,845 of 30,000 ILS | 15 | 1 | 2 |
| s4 | Infeasible, 3 alternatives and a question for Noa | 51 | 5 | 3 |

To see what the team changed compared with the single agent of Stage 1, read [before-after.md](before-after.md). The plans in simple words are in [outputs/for_noa](../outputs/for_noa/).

**Example, s1:** Logistics did not tell Noa that the same hotels can be divided in a way that costs the group 400 ILS less. Control vetoed it. Logistics kept its rooms, because in the cheaper division Noa is the only one of the group in her hotel. Now the plan shows Noa the cheaper division, who would pay more and who would pay less.

All eight vetoes were about false or missing reasons, not about broken hard rules. s2 had no veto, and we did not add one to the trace to make it look better.

**s3 needed a second run.** In the first try of this run, Control vetoed s3 three times: a wrong sum, a single room that the plan did not mention, and a false sentence about who sleeps alone. After 3 rounds the team stopped and saved the case for a human, as the flow above says. We ran s3 again, and the plan in `outputs/` is from that second run. The stop shows that the limit of 3 rounds works, and also that the team does not always agree on the first try.

## Why Eilat in s1 and s3?
Athens is not possible in any scenario, because of Yael's passport. In s2 London is too expensive, so Eilat is the only option. In s1 and s3 London fits the budget too, so Eilat is a choice of the Logistics Agent, not a must.

In our first full run the agent explained this choice unfairly. It wrote that London's quiet hotel has too many steps for Dana, although Noa could sleep there and Dana in another hotel, exactly as the group is split in Eilat. Control had missed it, because every sentence was true. We fixed it in three places:
1. Code measures every possible destination in the same way (`destination_comparison`): the longest stay, and a quiet hotel for Noa.
2. Control vetoes a plan that hides this price, or that is unfair to another destination.
3. The plan tells Noa that this is a preference, and that she can choose London.

The agent still chose Eilat. We did not push it to any destination.

## A cheaper room division that we had missed
After the first submission we checked the plans again and found a mistake that the agents and the official validator had not caught. In s1, s2 and s3 the same hotels could be divided in a cheaper way, with Noa still in the quiet hotel. The s3 plan even told Noa that the only alternative was everyone in one hotel.

The cause was in our code: it compared only swaps of places between two people, and never a change of room types. Now code finds the cheapest division of the same hotels (`cheaper_rooms`), and Control vetoes a plan that does not mention it. Then we ran all four scenarios again, and those are the plans in `outputs/`.

## Notes that code adds to every plan
An external review of the plans then found two things that Noa was not told:
- Nobody asked the travelers who they want to share a room with. Now every plan says so, and lists other ways to share for the same group price.
- In s4, London fits the budget if one traveler stays home. The team had left this out on purpose, so as not to choose someone to leave behind, but Noa did not know about it. Now the question mentions it, without suggesting who.

We also added that the price of Yael's new passport is not included in the Athens plan.

A second external review found that the s2 plan did not say how long Itai, who is vegetarian, has no open restaurant: from Friday at 15:00 until Sunday at 12:00. Now code checks this in every plan and tells Noa.

The same review said that the question in s4 was hard to read. Now code opens Noa's page with a short question. It says next to the price of Athens that the new passport is not included, and shows how much of the extra cost of London cannot be avoided. The full question and the long lists of notes are still on the page, and open with a click.

Code writes these notes, like the notes about money, while the team runs. All of them are in the plans and the traces of the submitted run.

## Nobody alone in a hotel
In our previous run, in s1, s2 and s3, Noa slept in the quiet hotel and was the only one of the group there. The plans said so, but this is a strange result for a trip of friends. The cause was in our code: it gave Logistics only the cheapest divisions of the rooms, and the cheapest one often leaves one person alone in a hotel.

We did not change the plans by hand. We gave the agents a second list of facts: the cheapest divisions where nobody is alone in a hotel. The prompts say that being alone in a hotel is a real disadvantage, that a lower price alone is not a good reason when the budget covers both, and that the plan must say what each choice costs. Then we ran all four scenarios again.

In the new plans Noa shares a room with Dana in the quiet hotel in every plan in Eilat and Athens. Itai has a single room, in the same hotel as Ran and Yael. In s2 the new plan is even cheaper, 15,725 instead of 16,220 ILS. In s1 and s3 it costs more, and the plans tell Noa about the cheaper divisions and who would pay what. In London (s4) Noa is still alone, because the quiet hotel there has 18 steps and Dana cannot use it. The plan says so.

**A false reason that we fixed in this run.** In s4 the Travel Agent first wrote that London would put Ran over his personal cap. That was not true: his lowest cost in London is 4,165 of his 4,500. Control does not check the reasons that the Travel Agent gives for the options it did not choose, and the Travel Agent did not have the caps in its facts. Now it gets the lowest cost of every traveler with a cap (`personal_caps`), and its prompt says not to claim that an option breaks a limit unless the facts show it. We ran s3 and s4 again after this fix. s1 and s2 ran before it, so in them Control saw the facts about the destinations without this one field. Their plans passed all the checks, and we did not run them again only to add it.
