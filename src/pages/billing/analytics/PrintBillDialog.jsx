import { useMemo, useState } from 'react';
import { dateTime, rupees } from '../../../utils/format';
import { dayKey, dayLabel } from './billDays';

/** Pick one bill from the current selection, grouped by day, and print it
 *  again on the receipt printer. */
export default function PrintBillDialog({ bills, onClose, onPrint }) {
  const [search, setSearch] = useState('');
  const [chosenId, setChosenId] = useState(null);

  const days = useMemo(() => {
    const term = search.trim().toLowerCase();
    const map = new Map();
    for (const bill of bills) {
      if (term && ![bill.billNumber ?? bill.token, bill.total, bill.payment, bill.tableNo]
        .some((field) => String(field ?? '').toLowerCase().includes(term))) continue;
      const key = dayKey(bill.createdAt);
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(bill);
    }
    return [...map.entries()]
      .sort((a, b) => (a[0] < b[0] ? 1 : -1))
      .map(([key, dayBills]) => ({
        key,
        label: dayLabel(key),
        bills: dayBills.sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt)),
      }));
  }, [bills, search]);

  const chosen = bills.find((bill) => bill.id === chosenId) || null;

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal-content bulk-delete-modal">
        <div className="modal-header">
          <h2>Print bill</h2>
          <button type="button" className="modal-close" onClick={onClose}>×</button>
        </div>

        <div className="modal-body">
          <p className="modal-note">
            Select the bill to print. Bill numbers restart every day, so check
            the date and amount before printing.
          </p>

          <div className="search-panel">
            <input
              type="search"
              className="search-input"
              placeholder="Search by bill number, amount, payment or table…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          {days.length === 0 && <p className="modal-note">No bills match.</p>}

          {days.map((day) => (
            <div key={day.key} className="bulk-day">
              <div className="bulk-day-head">
                <strong>{day.label}</strong>
                <span className="bulk-day-count">{day.bills.length} bill{day.bills.length === 1 ? '' : 's'}</span>
              </div>
              <div className="bulk-day-list">
                {day.bills.map((bill) => (
                  <label key={bill.id} className={`bulk-row ${chosenId === bill.id ? 'checked' : ''}`}>
                    <input
                      type="radio"
                      name="print-bill"
                      checked={chosenId === bill.id}
                      onChange={() => setChosenId(bill.id)}
                    />
                    <span className="bulk-row-token">#{bill.billNumber ?? bill.token}</span>
                    <span className="bulk-row-time">{dateTime(bill.createdAt)}</span>
                    <span className="bulk-row-amount">{rupees(bill.total)}</span>
                    <span className="bulk-row-pay">{bill.payment}</span>
                  </label>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className="modal-actions">
          <button type="button" className="btn-cancel" onClick={onClose}>Cancel</button>
          <button
            type="button"
            className="btn-print-bill"
            disabled={!chosen}
            onClick={() => chosen && onPrint(chosen)}
          >
            {chosen
              ? `Print bill #${chosen.billNumber ?? chosen.token} · ${rupees(chosen.total)}`
              : 'Select a bill'}
          </button>
        </div>
      </div>
    </div>
  );
}
