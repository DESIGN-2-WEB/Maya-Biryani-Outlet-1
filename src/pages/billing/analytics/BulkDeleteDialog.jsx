import { useMemo } from 'react';
import { dateTime, rupees } from '../../../utils/format';
import { dayKey, dayLabel } from './billDays';

/** Bulk delete: every bill of the current selection grouped by day, with
 *  per-day and select-all ticks for clearing out unwanted bills in one go. */
export default function BulkDeleteDialog({ bills, selected, onToggle, onSelectAll, onSelectDay, isDayChecked, busy, onClose, onDelete }) {
  const days = useMemo(() => {
    const map = new Map();
    for (const bill of bills) {
      const key = dayKey(bill.createdAt);
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(bill);
    }
    return [...map.entries()]
      .sort((a, b) => (a[0] < b[0] ? 1 : -1))
      .map(([key, dayBills]) => ({
        key,
        label: dayLabel(key),
        bills: dayBills.sort((a, b) => (b.token || 0) - (a.token || 0)),
      }));
  }, [bills]);

  const allChecked = bills.length > 0 && bills.every((b) => selected.has(b.id));
  const total = bills.filter((b) => selected.has(b.id)).reduce((sum, b) => sum + (b.total || 0), 0);

  return (
    <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <div className="modal-content bulk-delete-modal">
        <div className="modal-header">
          <h2>Permanently delete bills</h2>
          <button type="button" className="modal-close" onClick={onClose} disabled={busy}>×</button>
        </div>

        <div className="modal-body">
          <p className="confirm-warning">
            Tick every unwanted bill and delete them in one go. Bill numbers
            restart daily — check each date before deleting.
          </p>

          <div className="bulk-toolbar">
            <label className="bulk-select-all">
              <input
                type="checkbox"
                checked={allChecked}
                onChange={() => onSelectAll()}
                disabled={busy}
              />
              Select all ({bills.length})
            </label>
            <span className="bulk-summary">
              {selected.size} selected · {rupees(total)}
            </span>
          </div>

          {days.length === 0 && <p className="modal-note">No bills for this period.</p>}

          {days.map((day) => (
            <div key={day.key} className="bulk-day">
              <label className="bulk-day-head">
                <input
                  type="checkbox"
                  checked={isDayChecked(day)}
                  onChange={() => onSelectDay(day)}
                  disabled={busy}
                />
                <strong>{day.label}</strong>
                <span className="bulk-day-count">{day.bills.length} bill{day.bills.length === 1 ? '' : 's'}</span>
              </label>
              <div className="bulk-day-list">
                {day.bills.map((bill) => (
                  <label key={bill.id} className={`bulk-row ${selected.has(bill.id) ? 'checked' : ''}`}>
                    <input
                      type="checkbox"
                      checked={selected.has(bill.id)}
                      onChange={() => onToggle(bill.id)}
                      disabled={busy}
                    />
                    <span className="bulk-row-token">#{bill.token}</span>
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
          <button type="button" className="btn-cancel" onClick={onClose} disabled={busy}>Cancel</button>
          <button
            type="button"
            className="btn-delete"
            disabled={busy || selected.size === 0}
            onClick={onDelete}
          >
            {busy ? 'Deleting…' : `Delete ${selected.size || ''} permanently`}
          </button>
        </div>
      </div>
    </div>
  );
}
