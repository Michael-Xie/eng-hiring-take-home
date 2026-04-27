import { useState, useEffect } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { seriesApi, postsApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [series, setSeries] = useState(null);
  const [loading, setLoading] = useState(true);
  const [savingPostId, setSavingPostId] = useState(null);
  const [editingPostId, setEditingPostId] = useState(null);
  const [editScheduledAt, setEditScheduledAt] = useState("");
  const [error, setError] = useState("");
  const [deleteConfirm, setDeleteConfirm] = useState(false);

  useEffect(() => {
    let cancelled = false;
    seriesApi
      .get(id)
      .then((data) => {
        if (!cancelled) setSeries(data);
      })
      .catch(() => setError("Series not found"))
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [id]);

  const handleReschedule = async (postId) => {
    setError("");
    setSavingPostId(postId);
    try {
      await postsApi.update(postId, {
        scheduled_at: new Date(editScheduledAt).toISOString(),
      });
      const updated = await seriesApi.get(id);
      setSeries(updated);
      setEditingPostId(null);
    } catch (err) {
      setError(err.message || "Reschedule failed");
    } finally {
      setSavingPostId(null);
    }
  };

  const handleDelete = async () => {
    setError("");
    try {
      await seriesApi.delete(id);
      navigate("/series");
    } catch (err) {
      setError(err.message || "Delete failed");
      setDeleteConfirm(false);
    }
  };

  if (loading) return <div className="loading">Loading series…</div>;
  if (!series) return <div className="error">{error || "Series not found"}</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <div>
          <h1>{series.name}</h1>
          <p style={{ margin: "0.25rem 0 0", color: "#6b7280", fontSize: "0.875rem" }}>
            <span className="platform">{series.platform}</span>
            {" · "}
            {series.frequency} {series.interval > 1 ? `(every ${series.interval} ${series.frequency === "daily" ? "days" : "weeks"})` : ""}
            {series.days_of_week ? ` · ${series.days_of_week}` : ""}
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <Link to="/series" className="btn">Back to list</Link>
          {!deleteConfirm ? (
            <button
              type="button"
              className="btn"
              style={{ color: "#dc2626", borderColor: "#dc2626" }}
              onClick={() => setDeleteConfirm(true)}
            >
              Delete
            </button>
          ) : (
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn primary"
                style={{ background: "#dc2626", borderColor: "#dc2626" }}
                onClick={handleDelete}
              >
                Confirm
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setDeleteConfirm(false)}
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      </div>
      {error && <div className="error">{error}</div>}
      <h2 style={{ fontSize: "1rem", margin: "1.5rem 0 0.75rem" }}>Posts</h2>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Title</th>
              <th>Scheduled</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {series.posts.length === 0 ? (
              <tr>
                <td colSpan={5}>No posts in this series.</td>
              </tr>
            ) : (
              series.posts.map((p, idx) => (
                <tr key={p.id}>
                  <td>{idx + 1}</td>
                  <td>{p.title}</td>
                  <td>
                    {editingPostId === p.id ? (
                      <input
                        type="datetime-local"
                        value={editScheduledAt}
                        onChange={(e) => setEditScheduledAt(e.target.value)}
                        disabled={savingPostId === p.id}
                        style={{ padding: "0.25rem 0.5rem", borderRadius: "4px", border: "1px solid #d1d5db" }}
                      />
                    ) : (
                      p.scheduled_at
                        ? format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")
                        : "—"
                    )}
                  </td>
                  <td>
                    <span className={`status status-${p.status}`}>{p.status}</span>
                  </td>
                  <td>
                    {p.status !== "published" && (
                      editingPostId === p.id ? (
                        <div style={{ display: "flex", gap: "0.35rem" }}>
                          <button
                            type="button"
                            className="btn small primary"
                            disabled={savingPostId === p.id}
                            onClick={() => handleReschedule(p.id)}
                          >
                            {savingPostId === p.id ? "Saving…" : "Save"}
                          </button>
                          <button
                            type="button"
                            className="btn small"
                            disabled={savingPostId === p.id}
                            onClick={() => setEditingPostId(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="btn small"
                          onClick={() => {
                            setEditingPostId(p.id);
                            setEditScheduledAt(
                              p.scheduled_at
                                ? new Date(p.scheduled_at).toISOString().slice(0, 16)
                                : ""
                            );
                            setError("");
                          }}
                        >
                          Reschedule
                        </button>
                      )
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
