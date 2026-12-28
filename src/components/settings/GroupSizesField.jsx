import useNumberGuard from '../../hooks/useNumberGuard';
import { EMPTY_SIZE } from './menuItemForm';

/**
 * Rows of size-name + price for group-priced items (solo / duo / …).
 *
 * With `singleAsPrice`, one row is shown as a plain price box with no size
 * name, so an ordinary item needs only a name and a price; adding a second
 * size turns the rows into a size list and the item into a group item.
 */
export default function GroupSizesField({ sizes, onChange, disabled, singleAsPrice = false }) {
  const guardNumber = useNumberGuard();
  const update = (idx, field, value) =>
    onChange(sizes.map((s, i) => (i === idx ? { ...s, [field]: value } : s)));
  const updatePrice = (idx, row, raw) => {
    const label = row.label.trim() || `size ${idx + 1}`;
    if (guardNumber(raw, { min: 1, message: `Size "${label}" needs a price above zero.` })) {
      update(idx, 'price', raw);
    }
  };
  const remove = (idx) => onChange(sizes.filter((_, i) => i !== idx));
  const add = () => onChange([...sizes, { ...EMPTY_SIZE }]);
  const priceOnly = singleAsPrice && sizes.length === 1;

  return (
    <div className="group-sizes-editor">
      <div className="group-sizes-head">
        <label htmlFor={priceOnly ? 'menu-item-price' : undefined}>
          {priceOnly ? 'Price (₹) *' : 'Sizes and prices *'}
        </label>
        <button type="button" className="group-size-add-btn" onClick={add} disabled={disabled}>
          + Add size
        </button>
      </div>
      {sizes.length === 0 && (
        <div className="field-note">Add at least one size, e.g. Solo — 299.</div>
      )}
      {sizes.map((row, idx) => (
        <div key={idx} className={`group-size-row${priceOnly ? ' is-single' : ''}`}>
          {!priceOnly && (
            <input
              type="text"
              value={row.label}
              onChange={(e) => update(idx, 'label', e.target.value)}
              placeholder="Size name (e.g. solo)"
              disabled={disabled}
            />
          )}
          <input
            id={priceOnly ? 'menu-item-price' : undefined}
            type="number"
            min="1"
            step="0.01"
            value={row.price}
            onChange={(e) => updatePrice(idx, row, e.target.value)}
            placeholder={priceOnly ? 'e.g. 150' : 'Price ₹'}
            disabled={disabled}
          />
          {!priceOnly && (
            <button
              type="button"
              className="group-size-remove-btn"
              onClick={() => remove(idx)}
              disabled={disabled || sizes.length <= 1}
              aria-label={`Remove size ${row.label || idx + 1}`}
            >
              ✕
            </button>
          )}
        </div>
      ))}
      {singleAsPrice && (
        <div className="field-note">
          {priceOnly
            ? 'Sold in sizes (e.g. solo / duo / family)? Tap + Add size.'
            : 'More than one size: this item is saved as a group item.'}
        </div>
      )}
    </div>
  );
}
