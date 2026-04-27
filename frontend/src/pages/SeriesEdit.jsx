import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { seriesApi } from "../api/client";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const DAYS = [
  { key: "monday", label: "Mon" },
  { key: "tuesday", label: "Tue" },
  { key: "wednesday", label: "Wed" },
  { key: "thursday", label: "Thu" },
  { key: "friday", label: "Fri" },
  { key: "saturday", label: "Sat" },
  { key: "sunday", label: "Sun" },
];

export default function SeriesEdit() {
  const navigate = useNavigate();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: "",
    description: "",
    platform: "youtube",
    start_date: "",
    frequency: "daily",
    interval: 1,
    days_of_week: [],
    end_type: "count",
    end_value: "",
  });

  const toggleDay = (day) => {
    setForm((f) => {
      const has = f.days_of_week.includes(day);
      return {
        ...f,
        days_of_week: has
          ? f.days_of_week.filter((d) => d !== day)
          : [...f.days_of_week, day],
      };
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);

    const payload = {
      name: form.name,
      description: form.description || null,
      platform: form.platform,
      start_date: new Date(form.start_date).toISOString(),
      frequency: form.frequency,
      interval: Number(form.interval),
      end_type: form.end_type,
      end_value:
        form.end_type === "until"
          ? form.end_value
          : Number(form.end_value),
    };

    if (form.frequency === "weekly") {
      payload.days_of_week = form.days_of_week;
    }

    try {
      await seriesApi.create(payload);
      navigate("/series");
    } catch (err) {
      setError(err.message || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>New series</h1>
        <Link to="/series" className="btn">Back to list</Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}
        <label>
          Name
          <input
            type="text"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            required
            placeholder="Series name"
          />
        </label>
        <label>
          Description (optional)
          <input
            type="text"
            value={form.description}
            onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
            placeholder="Short description"
          />
        </label>
        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => setForm((f) => ({ ...f, platform: e.target.value }))}
          >
            {PLATFORMS.map((pl) => (
              <option key={pl} value={pl}>{pl}</option>
            ))}
          </select>
        </label>
        <label>
          Start date
          <input
            type="datetime-local"
            value={form.start_date}
            onChange={(e) => setForm((f) => ({ ...f, start_date: e.target.value }))}
            required
          />
        </label>
        <label>
          Frequency
          <select
            value={form.frequency}
            onChange={(e) => setForm((f) => ({ ...f, frequency: e.target.value, days_of_week: [] }))}
          >
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </select>
        </label>
        <label>
          Interval
          <input
            type="number"
            min={1}
            max={30}
            value={form.interval}
            onChange={(e) => setForm((f) => ({ ...f, interval: e.target.value }))}
            required
          />
          <small style={{ color: "#6b7280", fontWeight: 400 }}>
            Every {form.interval} {form.frequency === "daily" ? "days" : "weeks"}
          </small>
        </label>
        {form.frequency === "weekly" && (
          <div style={{ marginBottom: "1rem" }}>
            <span style={{ fontSize: "0.875rem", fontWeight: 500, color: "#374151", display: "block", marginBottom: "0.5rem" }}>
              Days of week
            </span>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {DAYS.map((d) => {
                const active = form.days_of_week.includes(d.key);
                return (
                  <button
                    key={d.key}
                    type="button"
                    onClick={() => toggleDay(d.key)}
                    style={{
                      padding: "0.35rem 0.6rem",
                      borderRadius: "6px",
                      border: "1px solid",
                      borderColor: active ? "#2563eb" : "#d1d5db",
                      background: active ? "#2563eb" : "#fff",
                      color: active ? "#fff" : "#374151",
                      cursor: "pointer",
                      fontSize: "0.8125rem",
                    }}
                  >
                    {d.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
        <label>
          End type
          <select
            value={form.end_type}
            onChange={(e) => setForm((f) => ({ ...f, end_type: e.target.value, end_value: "" }))}
          >
            <option value="count">Number of posts</option>
            <option value="until">Until date</option>
          </select>
        </label>
        <label>
          {form.end_type === "count" ? "Number of posts" : "End date"}
          {form.end_type === "count" ? (
            <input
              type="number"
              min={1}
              value={form.end_value}
              onChange={(e) => setForm((f) => ({ ...f, end_value: e.target.value }))}
              required
            />
          ) : (
            <input
              type="date"
              value={form.end_value}
              onChange={(e) => setForm((f) => ({ ...f, end_value: e.target.value }))}
              required
            />
          )}
        </label>
        <div className="form-actions">
          <button type="submit" disabled={saving} className="btn primary">
            {saving ? "Creating…" : "Create series"}
          </button>
          <Link to="/series" className="btn">Cancel</Link>
        </div>
      </form>
    </div>
  );
}
