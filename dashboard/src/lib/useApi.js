import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Loads data for a component and tracks loading / error state.
 *
 *   const { data, error, loading, reload } = useApi(() => setupsApi.list(), []);
 *
 * Previous data stays visible while reloading (no flash to a skeleton), and
 * responses from an outdated request are ignored if the inputs changed.
 */
export function useApi(load, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [version, setVersion] = useState(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  useEffect(() => {
    let current = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    loadRef.current()
      .then((data) => current && setState({ data, error: null, loading: false }))
      .catch((error) => current && setState((s) => ({ data: s.data, error, loading: false })));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { ...state, reload, setData: (data) => setState((s) => ({ ...s, data })) };
}
