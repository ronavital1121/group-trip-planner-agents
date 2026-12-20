# Output files

- `trip_plan_s1.json` to `trip_plan_s4.json`: the plans.
- `trace_s1.json` to `trace_s4.json`: every message between the agents, in order. Each plan and its trace are from the same run. s1, s2 and s3 are from our last run of all four scenarios. In that run s4 stopped without a plan, so we fixed the cause, which affects only the alternatives of an impossible scenario, and ran s4 again, see [flow.md](../stage4-travel-agent/flow.md).
- [for_noa](for_noa/): the same plans as pages that a person can read.
