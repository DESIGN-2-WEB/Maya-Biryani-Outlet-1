import { useCallback, useMemo, useState } from 'react';
import { deleteBillPermanently } from '../../../api';
import { errorMessage } from '../../../api/client';
import ReprintBill from '../../../components/receipt/ReprintBill';
import MenuPopup, { MenuItem } from '../../../components/ui/MenuPopup';
import { dateTime, rupees } from '../../../utils/format';
import { dayKey } from './billDays';
import BulkDeleteDialog from './BulkDeleteDialog';
import PrintBillDialog from './PrintBillDialog';

const PAGE_SIZE = 50;

const COLUMNS = [
  { key: 'token', label: 'Bill No' },
  { key: 'createdAt', label: 'Date & time' },
  { key: 'orderType', label: 'Order type' },
  { key: 'itemCount', label: 'Items', align: 'center' },
  { key: 'total', label: 'Amount', align: 'right' },
  { key: 'payment', label: 'Payment' },
];

export default function AnalyticsBillRegister({ bills = [], onRefresh, notify }) {
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState({ field: 'token', order: 'desc' });
  const [page, setPage] = useState(1);
  const [busyId, setBusyId] = useState(null);
  const [confirming, setConfirming] = useState(null);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkSelected, setBulkSelected] = useState(() => new Set());
  const [printOpen, setPrintOpen] = useState(false);
  const [reprinting, setReprinting] = useState(null);
  const finishReprint = useCallback(() => setReprinting(null), []);

  const rows = useMemo(() => {
    const term = search.trim().toLowerCase();
    const decorated = bills.map((bill) => ({
      ...bill,
      itemCount: (bill.items || []).length,
    }));

    const filtered = term
      ? decorated.filter((bill) => [bill.token, bill.orderType, bill.payment]
        .some((field) => String(field ?? '').toLowerCase().includes(term)))
      : decorated;

    return [...filtered].sort((a, b) => {
      // Bill numbers start again at 1 every day, so over several days the
      // Bill No column sorts by day first and by number within the day;
      // otherwise every day's #1 would sit together.
      if (sort.field === 'token') {
        const byDay = dayKey(a.createdAt).localeCompare(dayKey(b.createdAt));
        const result = byDay || (a.token || 0) - (b.token || 0);
        return sort.order === 'asc' ? result : -result;
      }
      const left = sort.field === 'createdAt' ? new Date(a.createdAt).getTime() : a[sort.field];
      const right = sort.field === 'createdAt' ? new Date(b.createdAt).getTime() : b[sort.field];
      const result = typeof left === 'string' ? left.localeCompare(right) : (left || 0) - (right || 0);
      return sort.order === 'asc' ? result : -result;
    });
  }, [bills, search, sort]);

  const isDayChecked = (day) => day.bills.every((bill) => bulkSelected.has(bill.id));

  const toggleBulk = (id) => setBulkSelected((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });

  const deleteBulk = async () => {
    const targets = rows.filter((bill) => bulkSelected.has(bill.id));
    if (targets.length === 0) return;

    setBusyId('__bulk__');
    try {
      const results = await Promise.allSettled(targets.map((bill) => deleteBillPermanently(bill.id)));
      const failed = targets.filter((_, i) => results[i].status === 'rejected');
      const deleted = targets.length - failed.length;
      await onRefresh();
      setBulkOpen(false);
      setBulkSelected(new Set());
      if (failed.length) {
        const message = `Deleted ${deleted}. Failed: ${failed.map((b) => `#${b.token}`).join(', ')}`;
        notify?.(message, 'error');
      } else {
        notify?.(`Deleted ${deleted} bill${deleted === 1 ? '' : 's'} permanently`, 'success');
      }
    } catch (err) {
      // The refresh itself can fail after the deletes went through; without
      // this the dialog just sat there with no explanation.
      notify?.(errorMessage(err, 'Could not delete the bills'), 'error');
    } finally {
      setBusyId(null);
    }
  };

  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const visible = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);
  const registerTotal = rows.reduce((sum, bill) => sum + (bill.total || 0), 0);

  const toggleSort = (field) => setSort((prev) => ({
    field,
    order: prev.field === field && prev.order === 'desc' ? 'asc' : 'desc',
  }));

  const run = async (bill, action) => {
    setBusyId(bill.id);
    try {
      await action(bill.id);
      await onRefresh();
      notify?.(`Bill #${bill.token} deleted permanently`, 'success');
    } catch (err) {
      const message = errorMessage(err, 'The change could not be saved');
      notify?.(message, 'error');
    } finally {
      setBusyId(null);
      setConfirming(null);
    }
  };

  return (
    <div className="report-section">
      <div className="register-header">
        <h3>
          Bill register
          <span className="register-count">
            {rows.length} bill{rows.length === 1 ? '' : 's'} · page {safePage}/{totalPages}
          </span>
        </h3>
        <div className="register-pager">
          {/* The shared popup sits above the page and keeps itself on screen;
              drawn inside the section it ran off the left edge of a phone
              and was clipped by the section's sideways scrolling. */}
          <MenuPopup
            trigger="Manage bill"
            label="Manage bill"
            buttonClassName="toggle-hidden-btn manage-bill-trigger"
          >
            {(close) => (
              <>
                <MenuItem onClick={() => { close(); setPrintOpen(true); }}>Print bill</MenuItem>
                <MenuItem onClick={() => { close(); setBulkOpen(true); }} danger>
                  Permanently delete bills
                </MenuItem>
              </>
            )}
          </MenuPopup>
          <button type="button" className="toggle-hidden-btn" onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={safePage <= 1}>◀</button>
          <button type="button" className="toggle-hidden-btn" onClick={() => setPage((p) => Math.min(totalPages, p + 1))} disabled={safePage >= totalPages}>▶</button>
        </div>
      </div>

      <div className="search-panel">
        <input
          type="search"
          className="search-input"
          placeholder="Search by bill number, payment method or order type…"
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
        />
      </div>

      <div className="table-responsive">
        <table className="report-table register-table">
          <thead>
            <tr>
              {COLUMNS.map((column) => (
                <th key={column.key} className={column.align ? `align-${column.align}` : ''} onClick={() => toggleSort(column.key)}>
                  {column.label}
                  <span className="sort-indicator">
                    {sort.field === column.key ? (sort.order === 'asc' ? ' ▲' : ' ▼') : ''}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.length === 0 && (
              <tr><td colSpan={COLUMNS.length} className="no-data">No bills for this period</td></tr>
            )}
            {visible.map((bill) => (
              <tr key={bill.id}>
                <td className="bill-no-cell">{bill.token}</td>
                <td className="register-date">{dateTime(bill.createdAt)}</td>
                <td className="event-cell">{bill.orderType}</td>
                <td className="qty-cell" data-suffix={bill.itemCount === 1 ? ' item' : ' items'}>{bill.itemCount}</td>
                <td className="amount-cell">{rupees(bill.total)}</td>
                <td className="register-payment">{bill.payment}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {rows.length > 0 && (
        <div className="register-total">Total: {rupees(registerTotal)}</div>
      )}

      {confirming && (
        <div className="modal-overlay" onClick={(e) => e.target === e.currentTarget && setConfirming(null)}>
          <div className="modal-content confirm-modal">
            <h3>Permanently delete bill #{confirming.token}?</h3>
            <p>
              {rupees(confirming.total)} · {dateTime(confirming.createdAt)}
            </p>
            <p className="confirm-detail">
              Bill numbers restart daily, so check the date above — this deletes
              exactly the row you selected.
            </p>
            <p className="confirm-warning">
              This removes the bill from the books for good and cannot be undone.
            </p>
            <div className="modal-actions">
              <button type="button" className="btn-cancel" onClick={() => setConfirming(null)}>Cancel</button>
              <button
                type="button"
                className="btn-delete"
                disabled={busyId === confirming.id}
                onClick={() => run(confirming, deleteBillPermanently)}
              >
                {busyId === confirming.id ? 'Deleting…' : 'Delete permanently'}
              </button>
            </div>
          </div>
        </div>
      )}

      {printOpen && (
        <PrintBillDialog
          bills={rows}
          onClose={() => setPrintOpen(false)}
          onPrint={(bill) => {
            setPrintOpen(false);
            setReprinting(bill);
            notify?.(`Printing bill #${bill.billNumber ?? bill.token}`, 'info');
          }}
        />
      )}

      {reprinting && <ReprintBill bill={reprinting} onDone={finishReprint} />}

      {bulkOpen && (
        <BulkDeleteDialog
          bills={rows}
          selected={bulkSelected}
          onToggle={toggleBulk}
          onSelectAll={() => setBulkSelected(new Set(rows.map((b) => b.id)))}
          onSelectDay={(day) => {
            const all = day.bills;
            const next = new Set(bulkSelected);
            for (const bill of all) {
              if (next.has(bill.id) && isDayChecked(day)) next.delete(bill.id);
              else next.add(bill.id);
            }
            setBulkSelected(next);
          }}
          isDayChecked={isDayChecked}
          busy={busyId !== null}
          onClose={() => { setBulkOpen(false); setBulkSelected(new Set()); }}
          onDelete={deleteBulk}
        />
      )}
    </div>
  );
}
