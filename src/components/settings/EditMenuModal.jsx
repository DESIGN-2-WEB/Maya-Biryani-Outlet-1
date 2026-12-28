import { useCallback, useEffect, useMemo, useState } from 'react';
import { updateMenuItem } from '../../api';
import { errorMessage } from '../../api/client';
import Select from '../ui/Select';
import MenuItemFields from './MenuItemFields';
import ModalShell from './ModalShell';
import { useNotify } from '../notifications/notification-context';
import GroupSizesField from './GroupSizesField';
import { EMPTY, EMPTY_SIZE, byName, sizesFromItem, validate, validateGroup, categoriesInUse } from './menuItemForm';

export default function EditMenuModal({ onClose, categories = [], items = [], onRefresh }) {
  const itemCategories = useMemo(() => categoriesInUse(categories, items), [categories, items]);
  const [activeCategory, setActiveCategory] = useState(itemCategories[0] || '');
  // Items are tracked by id: a rename keeps the same item selected.
  const [selectedId, setSelectedId] = useState('');
  const [form, setForm] = useState(EMPTY);
  const [sizes, setSizes] = useState([{ ...EMPTY_SIZE }]);
  const [busy, setBusy] = useState(false);
  const notify = useNotify();

  const visible = useMemo(
    () => items.filter((i) => i.category === activeCategory).sort(byName),
    [items, activeCategory],
  );
  const selected = items.find((i) => i.id === selectedId) || null;
  const isGroup = Boolean(selected?.isGroup);

  const load = useCallback((item) => {
    setSelectedId(item ? item.id : '');
    setForm(item
      ? {
        name: item.name,
        price: item.price != null ? String(item.price) : '',
        category: item.category,
        imageUrl: item.imageUrl || '',
      }
      : EMPTY);
    setSizes(item ? sizesFromItem(item) : [{ ...EMPTY_SIZE }]);
  }, []);

  // A category tab that lost its last item falls back to the first tab.
  useEffect(() => {
    if (itemCategories.length > 0 && !itemCategories.includes(activeCategory)) {
      setActiveCategory(itemCategories[0]);
    }
  }, [itemCategories, activeCategory]);

  // Nothing selected yet (or the item went away): take the tab's first item.
  // A refresh after saving keeps the current selection and what was typed.
  useEffect(() => {
    if (!selected) load(visible[0]);
  }, [selected, visible, load]);

  const openCategory = (category) => {
    setActiveCategory(category);
    load(items.filter((i) => i.category === category).sort(byName)[0]);
  };

  const pick = (id) => {
    const item = items.find((i) => i.id === id);
    if (!item) return;
    load(item);
  };

  const submit = async (event) => {
    event.preventDefault();
    if (!selected) { notify('Select an item to edit.', 'error'); return; }

    let payload;
    if (isGroup) {
      const message = validateGroup({ ...form, sizes });
      if (message) { notify(message, 'error'); return; }
      const prices = {};
      for (const s of sizes) {
        if (s.label.trim() || String(s.price).trim()) prices[s.label.trim()] = Number(s.price);
      }
      payload = {
        name: form.name.trim(),
        imageUrl: form.imageUrl.trim(),
        group_prices: prices,
      };
    } else {
      const message = validate(form);
      if (message) { notify(message, 'error'); return; }
      payload = {
        name: form.name.trim(),
        price: Number(form.price),
        imageUrl: form.imageUrl.trim(),
      };
    }

    setBusy(true);
    try {
      await updateMenuItem(selected.name, payload);
      await onRefresh();
      notify(`Saved "${payload.name}".`, 'success');
    } catch (err) {
      notify(errorMessage(err, 'Could not update the item'), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalShell title="Edit menu item" onClose={onClose} busy={busy} size="edit-menu-modal-content">
      <form onSubmit={submit} noValidate>
        <div className="edit-menu-layout">
          <div className="edit-menu-sidebar">
            <div className="edit-menu-sidebar-title">Categories</div>
            <div className="edit-menu-category-list">
              {itemCategories.length === 0
                ? <div className="delete-menu-empty-note">No items yet.</div>
                : itemCategories.map((category) => (
                  <button
                    key={category}
                    type="button"
                    className={`edit-menu-sidebar-btn ${category === activeCategory ? 'active' : ''}`}
                    onClick={() => openCategory(category)}
                    disabled={busy}
                  >
                    {category}
                  </button>
                ))}
            </div>
          </div>

          <div className="edit-menu-main">
            <div className="form-group">
              <label htmlFor="edit-item-picker">Item to edit *</label>
              <Select
                id="edit-item-picker"
                value={selectedId}
                onChange={pick}
                options={visible.map((item) => ({
                  value: item.id,
                  label: item.isGroup ? `${item.name} (group)` : item.name,
                }))}
                placeholder="Select an item"
                keepCase
                disabled={busy}
              />
            </div>

            {selected?.isGroup && (
              <p className="modal-note modal-note-warn">
                “{selected.name}” is a group-priced item — edit its sizes and
                prices below. Saving keeps the group.
              </p>
            )}

            {isGroup ? (
              /* Group items share the name and image fields with single items;
                 the sizes editor takes the price field's place. */
              <MenuItemFields
                value={form}
                onChange={setForm}
                disabled={busy}
                priceField={false}
                showCategory={false}
                sizesSlot={<GroupSizesField sizes={sizes} onChange={setSizes} disabled={busy} />}
                previewPriceLabel="Group"
              />
            ) : (
              <MenuItemFields value={form} onChange={setForm} disabled={busy} showCategory={false} />
            )}
          </div>
        </div>


        <div className="modal-actions">
          <button type="button" className="btn-cancel" onClick={onClose} disabled={busy}>Close</button>
          <button type="submit" className="btn-add" disabled={busy || !selected}>
            {busy ? 'Saving…' : 'Save changes'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}
