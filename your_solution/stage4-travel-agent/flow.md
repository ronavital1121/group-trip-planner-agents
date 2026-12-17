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
| s1 | Feasible, Eilat, 18,675 of 38,000 ILS | 15 | 1 | 2 |
| s2 | Feasible, Eilat, 16,830 of 17,500 ILS | 15 | 1 | 2 |
| s3 | Feasible, Eilat, 18,675 of 30,000 ILS | 11 | 0 | 1 |
| s4 | Infeasible, 3 alternatives and a question for Noa | 39 | 2 | 2 |

To see what the team changed compared with the single agent of Stage 1, read [before-after.md](before-after.md). The plans in simple words are in [outputs/for_noa](../outputs/for_noa/).

**Example, s2:** Logistics wrote that if Noa took the single room, Dana would have to move to the noisy hotel too. Control vetoed it: Itai can take Noa's place, and Dana stays where she is. Logistics fixed the sentence in round 2, and the plan was approved.

All four vetoes were about false or missing reasons, not about broken hard rules. s3 had no veto, and we did not add one to the trace to make it look better.

## Why Eilat in s1 and s3?
Athens is not possible in any scenario, because of Yael's passport. In s2 London is too expensive, so Eilat is the only option. In s1 and s3 London fits the budget too, so Eilat is a choice of the Logistics Agent, not a must.

In our first full run the agent explained this choice unfairly. It wrote that London's quiet hotel has too many steps for Dana, although Noa could sleep there and Dana in another hotel, exactly as the group is split in Eilat. Control had missed it, because every sentence was true. We fixed it in three places:
1. Code measures every possible destination in the same way (`destination_comparison`): the longest stay, and a quiet hotel for Noa.
2. Control vetoes a plan that hides this price, or that is unfair to another destination.
3. The plan tells Noa that this is a preference, and that she can choose London.

The agent still chose Eilat. We did not push it to any destination.
