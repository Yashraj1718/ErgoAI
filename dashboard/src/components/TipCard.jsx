import { useState } from "react";
import { aiApi } from "../api/client.js";
import { useApi } from "../lib/useApi.js";
import { formatDateTime } from "../lib/format.js";
import { Icon } from "./Icon.jsx";

/** The weekly ergonomic tip for all setups (setupId undefined) or one setup. */
export function TipCard({ setupId }) {
  const tip = useApi(() => aiApi.tip(setupId), [setupId]);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState(null);

  const refresh = async () => {
    setRefreshing(true);
    setRefreshError(null);
    try {
      tip.setData(await aiApi.refreshTip(setupId));
    } catch (error) {
      setRefreshError(error.message);
    } finally {
      setRefreshing(false);
    }
  };

  const data = tip.data;
  return (
    <section className="tip" aria-labelledby="tip-title" aria-busy={tip.loading || refreshing}>
      <div className="tip-head">
        <h2 id="tip-title">This week's tip</h2>
        {data?.source === "gemini" && (
          <button type="button" className="icon-button" onClick={refresh} disabled={refreshing}
            aria-label="Write a new tip" title="Write a new tip">
            <Icon name="refresh" size={18} />
          </button>
        )}
      </div>
      {tip.loading && !data && <p className="muted">Reading your week…</p>}
      {tip.error && !data && <p className="muted">The tip isn't available right now.</p>}
      {data && <p className="tip-text">{data.content}</p>}
      {data?.generated_at && (
        <p className="tip-meta muted">Written {formatDateTime(data.generated_at)} from your alert counts only</p>
      )}
      {refreshError && <p className="field-error" role="alert">{refreshError}</p>}
    </section>
  );
}
