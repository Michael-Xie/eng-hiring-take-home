import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { seriesApi, parseApiDateTime } from "../api/client";
import { format } from "date-fns";

export default function SeriesList() {
  const [series, setSeries] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    seriesApi
      .list()
      .then((data) => {
        if (!cancelled) setSeries(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, []);

  if (loading) return <div className="loading">Loading series…</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <h1>Your series</h1>
        <Link to="/series/new" className="btn primary">New series</Link>
      </div>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Platform</th>
              <th>Frequency</th>
              <th>Starts</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {series.length === 0 ? (
              <tr>
                <td colSpan={5}>No series yet. <Link to="/series/new">Create one</Link>.</td>
              </tr>
            ) : (
              series.map((s) => (
                <tr key={s.id}>
                  <td>{s.name}</td>
                  <td><span className="platform">{s.platform}</span></td>
                  <td>
                    <span className="platform">
                      {s.frequency} {s.interval > 1 ? `(every ${s.interval} ${s.frequency === "daily" ? "days" : "weeks"})` : ""}
                      {s.days_of_week ? ` — ${s.days_of_week}` : ""}
                    </span>
                  </td>
                  <td>
                    {s.start_date
                      ? format(parseApiDateTime(s.start_date), "MMM d, yyyy HH:mm")
                      : "—"}
                  </td>
                  <td>
                    <Link to={`/series/${s.id}`} className="btn small">View</Link>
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
