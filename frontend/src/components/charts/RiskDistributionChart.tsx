import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

export type RiskDistributionItem = { category: string; count: number };
export default function RiskDistributionChart({ data }: { data: RiskDistributionItem[] }) {
  return <div className="chart-wrap" role="img" aria-label="Bar chart showing assessment count by residual risk category"><ResponsiveContainer width="100%" height="100%"><BarChart data={data} margin={{ top: 16, right: 12, bottom: 0, left: 0 }}><CartesianGrid stroke="#20334a" vertical={false} /><XAxis dataKey="category" stroke="#8ba0b6" tickLine={false} axisLine={false} /><YAxis allowDecimals={false} stroke="#8ba0b6" tickLine={false} axisLine={false} /><Tooltip contentStyle={{ background: '#101f33', border: '1px solid #29405a', borderRadius: 8 }} /><Bar dataKey="count" fill="#42d9f5" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>;
}
