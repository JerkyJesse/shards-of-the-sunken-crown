/** Pure quest objective resolver for the live corner Quest Tracker HUD. */
import * as db from './db';
import type { GameState } from './state';

export interface TrackedQuestItem {
  id: string;
  title: string;
  objective: string;
  isMain: boolean;
  step: number;
  totalSteps: number;
}

export interface QuestTrackerData {
  primary: TrackedQuestItem;
  sideQuests: TrackedQuestItem[];
  shardsCollected: number;
  shardsTotal: number;
  shardMask: boolean[];
  signature: string;
}

const SIDE_QUEST_ORDER = ['moonpetal', 'locket', 'treasure', 'bandits'] as const;

function maxQuestStage(qid: string): number {
  const q = db.QUESTS[qid];
  if (!q) return 0;
  return Math.max(...Object.keys(q.stages).map(Number));
}

/**
 * Resolves the active primary objective, active side quests, and Crown Shard progress
 * dynamically from the current GameState.
 */
export function resolveQuestTracker(state: GameState): QuestTrackerData {
  const shardMask = [1, 2, 3, 4, 5].map((i) => state.has(`shard_${i}`));
  const shardsCollected = shardMask.filter(Boolean).length;

  const mainDef = db.QUESTS.main;
  const mainMax = maxQuestStage('main');
  const mainStage = state.questStage('main');

  let primaryObjective: string;
  let primaryStep: number;

  if (mainStage < 0) {
    if (state.mapId === 'home' && !state.flags.has('talked_mom')) {
      primaryObjective = 'Speak with Mother before leaving home.';
    } else {
      primaryObjective = mainDef.stages[0];
    }
    primaryStep = 0;
  } else {
    const clamped = Math.min(mainMax, Math.max(0, mainStage));
    if (clamped === 4 && state.has('miners_pass')) {
      primaryObjective = "Seek the Ember Shard in Emberdeep, up Saltmere's north road.";
    } else {
      primaryObjective = mainDef.stages[clamped] ?? mainDef.stages[mainMax];
    }
    primaryStep = Math.min(mainMax, clamped + (clamped < mainMax ? 1 : 0));
  }

  const primary: TrackedQuestItem = {
    id: 'main',
    title: mainDef.name,
    objective: primaryObjective,
    isMain: true,
    step: primaryStep,
    totalSteps: mainMax,
  };

  const sideQuests: TrackedQuestItem[] = [];
  for (const qid of SIDE_QUEST_ORDER) {
    const def = db.QUESTS[qid];
    if (!def) continue;
    const st = state.questStage(qid);
    const maxSt = maxQuestStage(qid);
    if (st >= 0 && st < maxSt) {
      sideQuests.push({
        id: qid,
        title: def.name,
        objective: def.stages[st] ?? '',
        isMain: false,
        step: st + 1,
        totalSteps: maxSt,
      });
    }
  }

  const signature = [
    mainStage,
    primaryObjective,
    shardsCollected,
    ...sideQuests.map((sq) => `${sq.id}:${sq.step}`),
  ].join('|');

  return {
    primary,
    sideQuests,
    shardsCollected,
    shardsTotal: 5,
    shardMask,
    signature,
  };
}
