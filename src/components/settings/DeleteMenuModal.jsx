import { useEffect, useMemo, useState } from 'react';
import { deleteMenuItem } from '../../api';
import { errorMessage } from '../../api/client';
import { rupees } from '../../utils/format';
import { cardImageProps } from '../menu/cardImage';
import ModalShell from './ModalShell';
import { useNotify } from '../notifications/notification-context';
import { byName, categoriesInUse } from './menuItemForm';

export default function DeleteMenuModal({ onClose, categories: allCategories = [], items = [], onRefresh }) {
  const categories = useMemo(() => categoriesInUse(allCategories, items), [allCategories, items]);

  const [activeCategory, setActiveCategory] = useState(categories[0] || '');
  const [selected, setSelected] = useState(() => new Set());
  const [busy, setBusy] = useState(false);
  const notify = useNotify();

  const visible = useMemo(
    () => items.filter((i) => i.category === activeCategory).sort(byName),
    [items, activeCategory],
  );

  useEffect(() => {
    if (categories.length > 0 && !categories.includes(activeCategory)) setActiveCategory(categories[0]);
  }, [categories, activeCategory]);

  const toggle = (name) => setSelected((prev) => {
    const next = new Set(prev);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    return next;
  });

  const submit = async (event) => {
    event.preventDefault();
    const targets = [...selected];
    if (targets.length === 0) { notify('Select at least one item.', 'error'); return; }

    setBusy(true);
    try {
      const results = await Promise.allSettled(targets.map((name) => deleteMenuItem(name)));
      const failed = targets.filter((_, i) => results[i].status === 'rejected');
      const deleted = targets.length - failed.length;

      if (deleted > 0) await onRefresh();
      // Stay open for more deletions; only the failures stay selected.
      setSelected(new Set(failed));
      if (deleted > 0) notify(`Deleted ${deleted} item${deleted === 1 ? '' : 's'}.`, 'success');
      if (failed.length) notify(`Could not delete: ${failed.join(', ')}`, 'error');
    } catch (err) {
      notify(errorMessage(err, 'Could not delete the items'), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalShell title="Delete menu item" onClose={onClose} busy={busy} size="edit-menu-modal-content">
      <form onSubmit={submit}>
        <div className="edit-menu-layout">
          <div className="edit-menu-sidebar">
            <div className="edit-menu-sidebar-title">Categories</div>
            <div className="edit-menu-category-list">
              {categories.length === 0
                ? <div className="delete-menu-empty-note">No items yet.</div>
                : categories.map((category) => (
                  <button
                    key={category}
                    type="button"
                    className={`edit-menu-sidebar-btn ${category === activeCategory ? 'active' : ''}`}
                    onClick={() => { setActiveCategory(category); setSelected(new Set()); }}
                    disabled={busy}
                  >
                    {category}
                  </button>
                ))}
            </div>
          </div>

          <div className="edit-menu-main">
            <div className="delete-menu-toolbar">
              <button type="button" className="delete-menu-toolbar-btn" onClick={() => setSelected(new Set(visible.map((i) => i.name)))} disabled={busy}>
                Select all
              </button>
              <button type="button" className="delete-menu-toolbar-btn secondary" onClick={() => setSelected(new Set())} disabled={busy}>
                Clear
              </button>
              <div className="delete-menu-count">{selected.size} selected</div>
            </div>

            <div className="delete-menu-grid">
              {visible.length === 0 ? (
                <div className="delete-menu-empty-note">No items in this category.</div>
              ) : visible.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`menu-item delete-card-item ${selected.has(item.name) ? 'selected' : ''}`}
                  {...cardImageProps(item.imageUrl)}
                  onClick={() => toggle(item.name)}
                  disabled={busy}
                >
                  <div className="menu-item-info">
                    <div className="item-name">{item.name}</div>
                    <div className="item-price">
                      {item.isGroup ? 'Group' : rupees(item.price || 0)}
                    </div>
                  </div>
                  {selected.has(item.name) && (
                    <div className="delete-card-overlay"><div className="delete-card-checkmark">✓</div></div>
                  )}
                </button>
              ))}
            </div>
          </div>
        </div>


        <div className="modal-actions">
          <button type="button" className="btn-cancel" onClick={onClose} disabled={busy}>Close</button>
          <button type="submit" className="btn-delete" disabled={busy || selected.size === 0}>
            {busy ? 'Deleting…' : 'Delete selected'}
          </button>
        </div>
      </form>
    </ModalShell>
  );
}
