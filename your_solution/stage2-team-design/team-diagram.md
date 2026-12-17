# Team Diagram

The agents do not talk to each other. Every message goes through the Travel Agent and is written to the trace.

```mermaid
flowchart TD
    N["Noa (human)"]
    TA["Travel Agent<br/>order, budget frame, messages, stopping"]
    L["Logistics Agent<br/>destination, transport, hotels, documents"]
    I["Itinerary Agent<br/>daily activities"]
    C["Control Agent<br/>checks rules and reasons, has veto"]
    T[("Code tools and data<br/>destination_check, destination_comparison,<br/>cost_calculator, rule_checker")]

    N -->|"scenario"| TA
    TA -->|"plan, or alternatives + one question"| N
    TA <-->|"task, veto reason / proposal"| L
    TA <-->|"task, veto reason / proposal"| I
    TA <-->|"proposal / approve or veto"| C

    TA -.-> T
    L -.-> T
    I -.-> T
    C -.-> T
```

Solid lines are messages between agents. Dotted lines are calls to code, not to another agent.

## How the team works

1. **Check:** the Travel Agent runs `destination_check`. If no destination can meet all the constraints, it goes to step 6.
2. **Budget frame:** the Travel Agent splits the money between transport and lodging, and activities.
3. **Logistics** proposes a destination, transport, hotels and documents. **Control** checks them.
4. **Itinerary** proposes the days. **Control** checks the full plan.
5. **After a veto,** the Travel Agent returns the proposal to the agent responsible, with the reason, and Control checks it again. There are 3 rounds at most.
6. **The end:** the plan is approved, or the Travel Agent stops and asks Noa. In that case it gives her an explanation, at least 2 full alternatives that Control checked, and one question.

## Example of a veto

This example shows the process. It is not taken from a real run.

```mermaid
sequenceDiagram
    participant I as Itinerary
    participant TA as Travel Agent
    participant C as Control
    I->>TA: propose A-ETH-03 (Underwater Observatory) for everyone
    TA->>C: check this proposal
    C->>TA: veto, 40 steps and Dana can climb 10
    TA->>I: revise, round 2, with the veto reason
    I->>TA: replace it with A-ETH-08 (spa)
    TA->>C: check again
    C->>TA: approve
```
