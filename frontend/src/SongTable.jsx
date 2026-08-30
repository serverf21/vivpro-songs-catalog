// Flags are named "{column}_..." except this one literal exception from
// normalize.py's rule 6 (the flag name is fixed by DECISIONS/notes.md).
const FLAG_COLUMN_OVERRIDES = { duration_unit_corrected: "duration_ms" };

function flagsForColumn(row, column) {
  const flags = row.data_quality_flags || [];
  return flags.filter(
    (f) => FLAG_COLUMN_OVERRIDES[f] === column || f.startsWith(`${column}_`)
  );
}

export default function SongTable({
  rows,
  columns,
  sortBy,
  order,
  onSort,
  sortable,
  onRate,
  ratingErrors,
}) {
  if (rows.length === 0) {
    return <p className="empty">No songs to show.</p>;
  }

  return (
    <table className="songs-table">
      <thead>
        <tr>
          {columns.map((col) => (
            <th
              key={col}
              onClick={sortable ? () => onSort(col) : undefined}
              className={sortable ? "sortable" : ""}
            >
              {col}
              {sortable && sortBy === col ? (order === "asc" ? " ▲" : " ▼") : ""}
            </th>
          ))}
          <th>rating</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            {columns.map((col) => {
              const flags = flagsForColumn(row, col);
              return (
                <td
                  key={col}
                  className={flags.length ? "flagged" : ""}
                  title={flags.length ? flags.join(", ") : undefined}
                >
                  {flags.length > 0 && <span className="flag-dot" aria-hidden="true" />}
                  {row[col] === null || row[col] === undefined ? "" : String(row[col])}
                </td>
              );
            })}
            <td>
              <span className="stars" title={ratingErrors[row.id] || ""}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <span
                    key={n}
                    className={
                      "star" +
                      (row.rating >= n ? " filled" : "") +
                      (ratingErrors[row.id] ? " error" : "")
                    }
                    onClick={() => onRate(row.id, n)}
                  >
                    &#9733;
                  </span>
                ))}
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
