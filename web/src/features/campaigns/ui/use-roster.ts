import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ApiError } from "@/api/transport";
import { campaign, campaignKey, Offline, save, type CampaignView } from "../api/campaign";
import {
  begin,
  draft,
  edit,
  finish,
  identity,
  uniform,
  type Draft,
  type Fields,
  type Result,
  type Scope,
} from "../model/draft";

function rejected(error: unknown): Result {
  if (error instanceof Offline) return "offline";
  if (error instanceof ApiError) {
    if (error.status === 409) return error.problem.code === "number_taken" ? "occupied" : "changed";
    if (error.status === 422) return "invalid";
  }
  return "uncertain";
}

type Ledger = Record<string, Draft>;

export function useRoster(scope: Scope, csrf: string) {
  const cache = useQueryClient();
  const query = useQuery({
    ...campaign(scope, csrf),
    enabled: !!scope.campaign,
  });
  const mutation = useMutation({
    mutationFn: save,
    retry: false,
    gcTime: 0,
    networkMode: "always",
  });
  const active = useRef<Scope | null>(null);
  const numberInput = useRef<HTMLInputElement>(null);
  const uniformHeading = useRef<HTMLHeadingElement>(null);
  const pending = useRef(new Set<AbortController>());
  const ledger = useRef<Ledger>({});
  const [drafts, setDrafts] = useState<Ledger>({});
  const key = identity(scope);
  const view = query.data;
  const state = drafts[key] ?? draft(view?.member_revision, view?.choice);

  useLayoutEffect(() => {
    active.current = scope;
    return () => {
      active.current = null;
    };
  }, [scope]);

  useEffect(() => {
    const requests = pending.current;
    return () => {
      for (const request of requests) request.abort();
      requests.clear();
    };
  }, [csrf]);

  function record(id: string, next: Draft) {
    ledger.current = { ...ledger.current, [id]: next };
    setDrafts(ledger.current);
  }

  function change(fields: Partial<Fields>) {
    record(key, edit(ledger.current[key] ?? state, fields));
  }

  function restore(data: CampaignView) {
    const current = ledger.current[key] ?? state;
    const saved = draft(data.member_revision, data.choice);
    record(key, { ...saved, version: current.version + 1, sequence: current.sequence });
  }

  async function refresh(): Promise<boolean> {
    try {
      const result = await query.refetch({ throwOnError: true });
      return result.isSuccess && result.fetchStatus === "idle";
    } catch {
      return false;
    }
  }

  async function submit() {
    const current = ledger.current[key] ?? state;
    const registration = scope.registration;
    if (!view || !registration || current.pending || current.revision !== view.member_revision)
      return;
    const choice = uniform(current.fields, view.profile);
    if (
      !choice ||
      view.phase !== "open" ||
      view.ordered ||
      Date.parse(view.closes_at) <= Date.now()
    )
      return;
    const { attempt, state: waiting } = begin(scope, current);
    record(key, waiting);
    const controller = new AbortController();
    pending.current.add(controller);
    const signal = controller.signal;
    let result: Result;
    let accepted: CampaignView | undefined;
    try {
      accepted = await mutation.mutateAsync({
        scope,
        csrf,
        signal,
        body: { registration_id: registration, revision: current.revision, choice },
      });
      result = "accepted";
    } catch (error) {
      result = rejected(error);
    }
    try {
      if (signal.aborted) return;
      // This page may already show another campaign. Refresh the original key
      // even when its last observer left and React Query collected the entry.
      if (result !== "offline") {
        const origin = attempt.origin;
        const queryKey = campaignKey(origin);
        // An older GET may describe the team before this attempt. Do not reuse
        // that promise or let its response replace a confirmed shirt number.
        await cache.cancelQueries({ queryKey, exact: true });
        if (signal.aborted) return;
        if (accepted && cache.getQueryState(queryKey))
          cache.setQueryData<CampaignView>(queryKey, (old) =>
            old && old.member_revision > accepted.member_revision ? old : accepted,
          );
        await cache.fetchQuery(campaign(origin, csrf)).catch(() => undefined);
      }
      if (signal.aborted) return;
      const latest = ledger.current[key];
      if (!latest) return;
      const decision = finish(latest, active.current, attempt, result);
      if (decision.state === latest) return;
      const updated = accepted
        ? { ...decision.state, revision: accepted.member_revision }
        : decision.state;
      record(key, updated);
      if (decision.focus) numberInput.current?.focus();
    } finally {
      pending.current.delete(controller);
    }
  }

  return { query, state, numberInput, uniformHeading, change, submit, refresh, restore };
}

export type Roster = ReturnType<typeof useRoster>;
