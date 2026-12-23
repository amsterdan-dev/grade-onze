import type { CampaignView, CreationBrief } from "@/api/generated/models";

export type {
  ArtBoard,
  ArtCommand,
  ArtProof,
  ArtScope,
  CampaignView,
  CreationBrief,
} from "@/api/generated/models";

export type StudioView = CreationBrief & Pick<CampaignView, "phase" | "captain">;
