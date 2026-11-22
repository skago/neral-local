"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PcosApiError } from "../lib/api/client";

export function usePcosResource<T>(loader: () => Promise<T>, dependencies: readonly unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // Guards against stale async completions: if a second refresh() starts
  // before the first finishes, the first result is discarded. This prevents
  // a late-arriving duplicate fetch (caused by useEffect firing twice when
  // useCallback's reference changes) from overwriting newer state with a
  // fresh-but-identical data object — which would cascade into useLayoutEffect
  // re-runs that wipe out the user's in-progress form edits.
  const requestId = useRef(0);

  const refresh = useCallback(async () => {
    const currentId = ++requestId.current;
    setLoading(true);
    setError(null);
    try {
      const result = await loader();
      // Only apply the result if this is still the latest request.
      if (currentId !== requestId.current) return;
      setData(result);
    }
    catch (caught) {
      if (currentId !== requestId.current) return;
      setError(caught instanceof PcosApiError ? `${caught.message} (${caught.code})` : "Unexpected request failure");
    }
    finally {
      if (currentId === requestId.current) {
        setLoading(false);
      }
    }
  // The caller owns dependency stability and supplies primitive identifiers.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies);

  useEffect(() => { void refresh(); }, [refresh]);
  return { data, setData, loading, error, refresh };
}
