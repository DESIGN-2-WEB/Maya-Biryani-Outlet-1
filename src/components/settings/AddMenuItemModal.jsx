import { useEffect, useState } from 'react';
import { createMenuItem } from '../../api';
import { errorMessage } from '../../api/client';
import MenuItemFields from './MenuItemFields';
import ModalShell from './ModalShell';
import { useNotify } from '../notifications/notification-context';
import GroupSizesField from './GroupSizesField';
import { EMPTY, EMPTY_SIZE, focusName, validate, validateGroup, filledSizes, sizesPriceLabel } from './menuItemForm';

export default function AddMenuItemModal({ onClose, categories = [], onRefresh }) {
  const [form, setForm] = useState(EMPTY);
  const [sizes, setSizes] = useState([{ ...EMPTY_SIZE }]);
  const [busy, setBusy] = useState(false);
  const notify = useNotify();

  // Default to the first category once they have loaded.
  useEffect(() => {
    setForm((prev) => (prev.category || categories.length === 0 ? prev : { ...prev, category: categories[0] }));
  }, [categories]);

  // One form for every item: a single price is an ordinary item, two or more
  // sizes make it a group item. Blank extra rows do not count.
  const filled = filledSizes(sizes);
  const isGroup = filled.length > 1;
  const singlePrice = (filled[0] || sizes[0] || EMPTY_SIZE).price;

  const submit = async (event) => {
    event.preventDefault();

    const data = new FormData();
    data.append('name', form.name.trim());
    data.append('category', form.category);
    if (form.imageUrl.trim()) data.append('image_url', form.imageUrl.trim());

    if (isGroup) {
      const message = validateGroup({ ...form, sizes });
      if (message) { notify(message, 'error'); return; }
      const prices = {};
      for (const s of filled) prices[s.label.trim()] = Number(s.price);
      data.append('is_group', 'true');
      data.append('group_prices', JSON.stringify(prices));
    } else {
      const message = validate({ ...form, price: singlePrice });
      if (message) { notify(message, 'error'); return; }
      data.append('price', String(Number(singlePrice)));
    }

    setBusy(true);
    try {
      await createMenuItem(data);
      await onRefresh();
      // Stay open for the next item: same category, empty fields.
      notify(`"${form.name.trim()}" added to the menu${isGroup ? ' as a group item' : ''}.`, 'success');
      setForm((prev) => ({ ...EMPTY, category: prev.category }));
      setSizes([{ ...EMPTY_SIZE }]);
      focusName();
    } catch (err) {
      notify(errorMessage(err, 'Could not add the item'), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalShell title="Add menu item" onClose={onClose} busy={busy} size="menu-modal-content">
      <form onSubmit={submit} noValidate>
        <MenuItemFields
          value={{ ...form, price: singlePrice }}
          onChange={({ price: _price, ...next }) => setForm(next)}
          categories={categories}
          disabled={busy}
          priceField={false}
          sizesSlot={<GroupSizesField sizes={sizes} onChange={setSizes} disabled={busy} singleAsPrice />}
          previewPriceLabel={isGroup ? sizesPriceLabel(sizes) : undefined}
        />

        <div className="modal-actions">
          <button type="button" className="btn-cancel" onClick={onClose} disabled={busy}>Close</button>
          <button type="submit" className="btn-add" disabled={busy}>
            {busy ? 'Adding…' : 'Add to menu'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}
