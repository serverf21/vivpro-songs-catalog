import { CartesianGrid, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";

export default function EnergyDanceabilityChart({ data }) {
  const points = data.filter((s) => s.danceability != null && s.energy != null);

  return (
    <ScatterChart width={480} height={320} margin={{ top: 16, right: 16, bottom: 16, left: 16 }}>
      <CartesianGrid strokeDasharray="3 3" />
      <XAxis type="number" dataKey="danceability" name="danceability" domain={[0, 1]} />
      <YAxis type="number" dataKey="energy" name="energy" domain={[0, 1]} />
      <Tooltip cursor={{ strokeDasharray: "3 3" }} />
      <Scatter data={points} fill="#3366cc" />
    </ScatterChart>
  );
}
