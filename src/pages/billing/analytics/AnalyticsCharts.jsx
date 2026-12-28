import {
  ArcElement,
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Title,
  Tooltip,
} from 'chart.js';
import { Bar, Doughnut, Line } from 'react-chartjs-2';
import { rupees } from '../../../utils/format';

ChartJS.register(
  CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend,
  ArcElement, PointElement, LineElement, Filler,
);

// One palette for every chart so a payment method keeps its colour across the page.
const SERIES = [
  { fill: 'rgba(250, 223, 18, 0.8)', stroke: 'rgba(224, 196, 0, 1)' },
  { fill: 'rgba(124, 104, 230, 0.8)', stroke: 'rgba(96, 76, 200, 1)' },
  { fill: 'rgba(33, 150, 243, 0.8)', stroke: 'rgba(13, 110, 253, 1)' },
  { fill: 'rgba(38, 145, 115, 0.8)', stroke: 'rgba(20, 110, 88, 1)' },
  { fill: 'rgba(130, 122, 160, 0.8)', stroke: 'rgba(98, 90, 130, 1)' },
  { fill: 'rgba(236, 100, 75, 0.8)', stroke: 'rgba(200, 70, 50, 1)' },
];

const BASE_OPTIONS = { responsive: true, maintainAspectRatio: false };

/** Long item names squeezed the bars and were cut off at the left edge of a
 *  phone; the axis shows a shortened name, the tooltip still the full one. */
function shortName(name) {
  const limit = window.innerWidth <= 600 ? 16 : 30;
  return name.length > limit ? `${name.slice(0, limit - 1).trimEnd()}…` : name;
}

const ITEMS_OPTIONS = {
  ...BASE_OPTIONS,
  indexAxis: 'y',
  plugins: { legend: { display: false } },
  scales: {
    y: { ticks: { callback(value) { return shortName(String(this.getLabelForValue(value))); } } },
  },
};

function ChartCard({ title, hasData, emptyText, children }) {
  return (
    <div className="chart-container">
      <div className="chart-title">{title}</div>
      <div className="chart-canvas">
        {hasData ? children : <div className="chart-placeholder">{emptyText}</div>}
      </div>
    </div>
  );
}

export default function AnalyticsCharts({ topItems = [], paymentTotals = {}, trend = [] }) {
  // Chart.js draws on a canvas and cannot read var(--…): hand it the theme's
  // text colour, or its grey labels vanish on the dark cards.
  ChartJS.defaults.color = getComputedStyle(document.documentElement).getPropertyValue('--muted').trim();

  const paymentLabels = Object.keys(paymentTotals);

  const itemsChart = {
    labels: topItems.map((item) => item.name),
    datasets: [{
      label: 'Quantity sold',
      data: topItems.map((item) => item.qty),
      backgroundColor: SERIES[0].fill,
      borderColor: SERIES[0].stroke,
      borderWidth: 2,
    }],
  };

  const paymentChart = {
    labels: paymentLabels,
    datasets: [{
      data: paymentLabels.map((label) => paymentTotals[label]),
      backgroundColor: paymentLabels.map((_, i) => SERIES[i % SERIES.length].fill),
      borderColor: paymentLabels.map((_, i) => SERIES[i % SERIES.length].stroke),
      borderWidth: 2,
    }],
  };

  const trendChart = {
    labels: trend.map((point) => point.label),
    datasets: [{
      label: 'Sales',
      data: trend.map((point) => point.total),
      borderColor: SERIES[0].stroke,
      backgroundColor: 'rgba(250, 223, 18, 0.12)',
      borderWidth: 2,
      fill: true,
      tension: 0.4,
      pointBackgroundColor: SERIES[0].stroke,
      pointBorderColor: '#fff',
      pointBorderWidth: 2,
      pointRadius: 4,
    }],
  };

  return (
    <>
      <div className="charts-grid">
        <ChartCard title="Top items by quantity" hasData={topItems.length > 0} emptyText="No sales in this period">
          <Bar data={itemsChart} options={ITEMS_OPTIONS} />
        </ChartCard>

        <ChartCard title="Payment methods" hasData={paymentLabels.length > 0} emptyText="No payment data">
          <Doughnut data={paymentChart} options={BASE_OPTIONS} />
        </ChartCard>

        <ChartCard title="Sales trend (last 7 days)" hasData={trend.length > 0} emptyText="No trend data">
          <Line data={trendChart} options={BASE_OPTIONS} />
        </ChartCard>
      </div>

      <div className="payment-breakdown">
        <h3>Payment breakdown</h3>
        {paymentLabels.length === 0 && <div className="no-data">No data</div>}
        {paymentLabels.map((method) => (
          <div key={method} className="payment-item">
            <span className="payment-method">{method}</span>
            <span className="payment-amount">{rupees(paymentTotals[method])}</span>
          </div>
        ))}
      </div>
    </>
  );
}
