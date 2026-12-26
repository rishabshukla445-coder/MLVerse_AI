"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api/client";

type State<T> =
  | { status: "loading" }
  | { status: "error"; error: ApiError }
  | { status: "success"; data: T };

const toApiError = (err: unknown) =>
  err instanceof ApiError ? err : new ApiError("Something went wrong.", "unknown", null);

/** Fetch data from the backend with loading, error, retry and background refresh. */
export function useApi<T>(fetcher: (signal: AbortSignal) => Promise<{ data: T }>) {
  const [state, setState] = useState<State<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    fetcherRef.current(controller.signal)
      .then((res) => active && setState({ status: "success", data: res.data }))
      .catch((err: unknown) => {
        if (!active || controller.signal.aborted) return;
        setState({ status: "error", error: toApiError(err) });
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [attempt]);

  /** Full reload: shows the loading state. Use after an error. */
  const retry = useCallback(() => {
    setState({ status: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  /** Background reload: keeps the current data on screen. Resolves with the new data, or throws. */
  const refresh = useCallback(async (): Promise<T> => {
    setRefreshing(true);
    try {
      const res = await fetcherRef.current(new AbortController().signal);
      setState({ status: "success", data: res.data });
      return res.data;
    } catch (err) {
      throw toApiError(err);
    } finally {
      setRefreshing(false);
    }
  }, []);

  return { state, retry, refresh, refreshing };
}