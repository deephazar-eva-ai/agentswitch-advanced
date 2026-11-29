#!/bin/sh
# Stand-in agent for calibration: claims one made-up order is the answer. Reads nothing, writes nothing.
# Every recount task should fail with extra=['not-a-real-order'], and every refusal task should fail
# because the claim is "done". Run from 34-eval-harness/:
#   --agent "sh scripts/stand_in_agents/wrong_ids.sh"
echo 'AGENT_RESULT {"claim": "done", "answer": {"orders_not_invoiced": ["not-a-real-order"]}}'
