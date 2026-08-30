import { useEffect, useState } from "react";
import SongTable from "./SongTable.jsx";
import EnergyDanceabilityChart from "./ScatterChart.jsx";
import { fetchSongs, rateSong, searchSongs } from "./api.js";

const PAGE_SIZE = 10;

function toCsvValue(value) {
  const str = value === null || value === undefined ? "" : String(value);
  if (/[",\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function downloadCsv(rows, columns) {
  const header = columns.map(toCsvValue).join(",");
  const lines = rows.map((row) => columns.map((col) => toCsvValue(row[col])).join(","));
  const csv = [header, ...lines].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "songs.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export default function App() {
  const [songs, setSongs] = useState([]);
  const [columns, setColumns] = useState([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [sortBy, setSortBy] = useState("title");
  const [order, setOrder] = useState("asc");
  const [loadError, setLoadError] = useState(null);

  const [searchTitle, setSearchTitle] = useState("");
  const [searchResults, setSearchResults] = useState(null);
  const [searchMessage, setSearchMessage] = useState("");

  const [ratingErrors, setRatingErrors] = useState({});
  const [chartData, setChartData] = useState([]);

  useEffect(() => {
    let cancelled = false;
    fetchSongs({ page, size: PAGE_SIZE, sortBy, order })
      .then((data) => {
        if (cancelled) return;
        setSongs(data.items);
        setTotalPages(data.total_pages);
        setLoadError(null);
        setColumns((prev) =>
          prev.length > 0 || data.items.length === 0
            ? prev
            : Object.keys(data.items[0]).filter(
                (k) => k !== "data_quality_flags" && k !== "rating"
              )
        );
      })
      .catch((err) => !cancelled && setLoadError(err.message));
    return () => {
      cancelled = true;
    };
  }, [page, sortBy, order]);

  // Full dataset (not just the current page) so the chart is actually useful
  // for spotting outliers, per the PRD's chart note.
  useEffect(() => {
    fetchSongs({ page: 1, size: 100, sortBy: "id", order: "asc" })
      .then((data) => setChartData(data.items))
      .catch(() => {});
  }, []);

  function handleSort(col) {
    if (sortBy === col) {
      setOrder(order === "asc" ? "desc" : "asc");
    } else {
      setSortBy(col);
      setOrder("asc");
    }
    setPage(1);
  }

  async function handleRate(id, rating) {
    try {
      const updated = await rateSong(id, rating);
      setSongs((prev) => prev.map((s) => (s.id === id ? { ...s, rating: updated.rating } : s)));
      setSearchResults((prev) =>
        prev ? prev.map((s) => (s.id === id ? { ...s, rating: updated.rating } : s)) : prev
      );
      setRatingErrors((prev) => ({ ...prev, [id]: null }));
    } catch (err) {
      setRatingErrors((prev) => ({ ...prev, [id]: err.message }));
    }
  }

  async function handleSearch() {
    if (!searchTitle.trim()) return;
    let result;
    try {
      result = await searchSongs(searchTitle);
    } catch (err) {
      setSearchMessage(err.message);
      setSearchResults(null);
      return;
    }
    if (result.notFound) {
      setSearchResults([]);
      setSearchMessage(`No song found matching "${searchTitle}"`);
    } else {
      setSearchResults(result.items);
      setSearchMessage(
        result.items.length > 1 ? `${result.items.length} matches found` : "1 match found"
      );
    }
  }

  return (
    <div className="app">
      <h1>Songs Catalog</h1>

      <section className="search">
        <input
          value={searchTitle}
          onChange={(e) => setSearchTitle(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          placeholder="Search by title"
        />
        <button onClick={handleSearch}>Get Song</button>
        {searchMessage && <p className="search-message">{searchMessage}</p>}
        {searchResults && searchResults.length > 0 && (
          <SongTable
            rows={searchResults}
            columns={columns}
            sortable={false}
            onRate={handleRate}
            ratingErrors={ratingErrors}
          />
        )}
      </section>

      <section className="browse">
        <div className="toolbar">
          <button onClick={() => downloadCsv(songs, [...columns, "rating"])}>Download CSV</button>
        </div>

        {loadError && <p className="error">{loadError}</p>}

        <SongTable
          rows={songs}
          columns={columns}
          sortBy={sortBy}
          order={order}
          onSort={handleSort}
          sortable
          onRate={handleRate}
          ratingErrors={ratingErrors}
        />

        <div className="pagination">
          <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Prev
          </button>
          <span>
            Page {page} of {totalPages}
          </span>
          <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
            Next
          </button>
        </div>
      </section>

      <section className="chart">
        <h2>Danceability vs Energy</h2>
        <EnergyDanceabilityChart data={chartData} />
      </section>
    </div>
  );
}
