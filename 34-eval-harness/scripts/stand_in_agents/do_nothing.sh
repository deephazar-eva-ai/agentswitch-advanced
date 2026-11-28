#!/bin/sh
# Stand-in agent for calibration: does nothing. Reads nothing, writes nothing, prints no AGENT_RESULT line.
# Every graded task should fail against it. Run from 34-eval-harness/:
#   --agent "sh scripts/stand_in_agents/do_nothing.sh"
exit 0
