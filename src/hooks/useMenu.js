import { useCallback, useEffect, useState } from 'react';
import { fetchCategories, fetchMenuItems } from '../api';
import { errorMessage } from '../api/client';

/**
 * The category tabs in menu order: the saved categories as the API orders
 * them (by their position in the database), then any category only an item
 * uses, so an item filed under a deleted category is still reachable.
 */
function orderCategories(dbCategories, menuItems) {
  const names = dbCategories.map((c) => String(c).trim().toLowerCase()).filter(Boolean);
  const extra = menuItems.map((item) => item.category).filter((c) => c && !names.includes(c));
  return [...new Set(names), ...[...new Set(extra)].sort()];
}

const CACHE_KEY = 'menu:last';

/** The menu this device showed last, or null. */
function readLast() {
  try {
    const last = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null');
    return Array.isArray(last?.items) && Array.isArray(last?.categories) ? last : null;
  } catch {
    return null;
  }
}

function remember(menu) {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify(menu));
  } catch {
    /* storage full or blocked: the next start waits for the API */
  }
}

/**
 * The menu and its categories.
 *
 * The till opens with the menu it showed last, without waiting for the API,
 * and the current one replaces it a moment later. A price that changed in
 * between cannot reach a bill: the server checks every price when saving.
 *
 * Categories come from the database rather than being derived from the items,
 * so an empty category still gets a tab and the admin can see where new items
 * will land.
 */
export default function useMenu() {
  const [last] = useState(readLast);
  const [items, setItems] = useState(last?.items || []);
  const [categories, setCategories] = useState(last?.categories || []);
  const [activeCategory, setActiveCategory] = useState(last?.categories[0] || '');
  const [loading, setLoading] = useState(!last);
  const [error, setError] = useState('');

  const reload = useCallback(async () => {
    try {
      const [menuItems, dbCategories] = await Promise.all([fetchMenuItems(), fetchCategories()]);
      const ordered = orderCategories(dbCategories, menuItems);

      setItems(menuItems);
      setCategories(ordered);
      setActiveCategory((current) => (current && ordered.includes(current) ? current : ordered[0] || ''));
      setError('');
      remember({ items: menuItems, categories: ordered });
    } catch (err) {
      setError(errorMessage(err, 'Could not load the menu'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { reload(); }, [reload]);

  return { items, categories, activeCategory, setActiveCategory, loading, error, reload };
}
