import { Mastra } from "@mastra/core";
import { facilitator } from "./agents/facilitator.ts";
import { compareWorkflow } from "./workflows/compare.ts";
import { interviewCoach, bossMaster, duelCoach } from "./agents/arena.ts";

export const mastra = new Mastra({ agents: { facilitator, interviewCoach, bossMaster, duelCoach }, workflows: { compareWorkflow } });
