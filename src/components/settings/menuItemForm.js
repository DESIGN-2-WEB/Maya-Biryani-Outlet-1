/** Checks and small helpers shared by the add, edit and delete item dialogs. */
import { rupees } from '../../utils/format';
import { orderedSizes } from '../../utils/sizes';

export const EMPTY = { name: '', price: '', category: '', imageUrl: '' };
export const EMPTY_SIZE = { label: '', price: '' };

export const byName = (a, b) => a.name.localeCompare(b.name);

/** Put the cursor back in the name field for the next entry. */
export const focusName = () => setTimeout(() => document.getElementById('menu-item-name')?.focus(), 0);

/** A group item's prices map -> rows for the size editor, in serving order. */
export function sizesFromItem(item) {
  const entries = orderedSizes(item?.prices);
  if (entries.length === 0) return [{ ...EMPTY_SIZE }];
  return entries.map(([label, price]) => ({ label, price: String(price) }));
}

// A picture link must be one the browser can load: a web address, a stored
// upload or an embedded image. Checked here so the admin gets a clear message
// instead of the browser's own "Please enter a URL" bubble.
export function imageError(imageUrl) {
  const value = imageUrl.trim();
  if (!value || /^(https?:\/\/|data:image\/)/i.test(value)) return '';
  return 'The image link must start with http:// or https:// (or leave it empty).';
}

export function validate({ name, price, category, imageUrl }) {
  if (!name.trim()) return 'Enter an item name.';
  const value = Number(price);
  if (!Number.isFinite(value) || value <= 0) return 'Enter a price above zero.';
  if (!category) return 'Choose a category.';
  return imageError(imageUrl);
}

export function validateGroup({ name, category, sizes, imageUrl }) {
  if (!name.trim()) return 'Enter an item name.';
  if (!category) return 'Choose a category.';
  const imageMessage = imageError(imageUrl);
  if (imageMessage) return imageMessage;
  const filled = sizes.filter((s) => s.label.trim() || String(s.price).trim());
  if (filled.length === 0) return 'Add at least one size with a price.';
  for (const s of filled) {
    if (!s.label.trim()) return 'Every size needs a name (e.g. Solo).';
    const value = Number(s.price);
    if (!Number.isFinite(value) || value <= 0) return `Size "${s.label.trim()}" needs a price above zero.`;
  }
  const labels = filled.map((s) => s.label.trim().toLowerCase());
  if (new Set(labels).size !== labels.length) return 'Size names must be unique.';
  return '';
}

/** The size rows that hold something: a blank extra row is ignored. */
export const filledSizes = (sizes) => sizes.filter((s) => s.label.trim() || String(s.price).trim());

/** "₹120" or "₹120 – ₹260" for the preview card of an item with sizes. */
export function sizesPriceLabel(sizes) {
  const values = filledSizes(sizes).map((s) => Number(s.price)).filter((n) => n > 0);
  if (values.length === 0) return rupees(0);
  const min = Math.min(...values);
  const max = Math.max(...values);
  return min === max ? rupees(min) : `${rupees(min)} – ${rupees(max)}`;
}

/** The categories that hold at least one item, in menu order. */
export function categoriesInUse(categories, items) {
  const used = new Set(items.map((i) => i.category).filter(Boolean));
  return categories.filter((c) => used.has(c));
}
