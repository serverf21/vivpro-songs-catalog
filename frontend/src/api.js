const BASE_URL = "http://localhost:8000";

export async function fetchSongs({ page, size, sortBy, order }) {
  const params = new URLSearchParams({ page, size, sort_by: sortBy, order });
  const res = await fetch(`${BASE_URL}/songs?${params}`);
  if (!res.ok) throw new Error(`Failed to load songs (${res.status})`);
  return res.json();
}

export async function searchSongs(title) {
  const params = new URLSearchParams({ title });
  const res = await fetch(`${BASE_URL}/songs/search?${params}`);
  if (res.status === 404) return { notFound: true };
  if (!res.ok) throw new Error(`Search failed (${res.status})`);
  return { items: await res.json() };
}

export async function rateSong(id, rating) {
  const res = await fetch(`${BASE_URL}/songs/${encodeURIComponent(id)}/rating`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rating }),
  });
  const body = await res.json();
  if (!res.ok) {
    const message = Array.isArray(body.detail)
      ? body.detail.map((d) => d.msg).join(", ")
      : body.detail;
    throw new Error(message || `Rating failed (${res.status})`);
  }
  return body;
}
