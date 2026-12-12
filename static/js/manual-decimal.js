/* Aritmética decimal exacta para la vista previa; el servidor confirma el resultado. */
const ManualDecimal = (() => {
  const SCALE = 100000000n;
  function parse(raw, places = 2, wholeDigits = 16) {
    const original = String(raw), text = original.trim();
    if (!text) return {error: 'Este campo es obligatorio.'};
    if (text.length > 256) return {error: 'El número excede el límite técnico de entrada.'};
    if (text.includes(',') && text.includes('.')) return {error: 'Usa solo coma o punto decimal, sin separadores de miles.'};
    const commas = (text.match(/,/g) || []).length;
    if (commas > 1) return {error: 'Usa un solo separador decimal, sin separadores de miles.'};
    const normalized = commas === 1 ? original.replace(',', '.') : original;
    const clean = normalized.trim();
    if (!/^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)$/.test(clean)) return {text: normalized, error: 'Escribe un número válido, sin letras ni separadores de miles.'};
    const [integer, fraction = ''] = clean.replace(/^[+-]/, '').split('.');
    if (fraction.length > places) return {text: normalized, error: `Usa como máximo ${places} decimales.`};
    const significant = integer.replace(/^0+/, '');
    if (significant.length > wholeDigits) return {error: `Usa como máximo ${wholeDigits} dígitos enteros.`};
    const units = BigInt(integer || '0') * (10n ** BigInt(places)) + BigInt(fraction.padEnd(places, '0') || '0');
    if (clean.startsWith('-') && units !== 0n) return {error: 'El valor no puede ser negativo.'};
    if (places === 8 && wholeDigits === 1 && units > SCALE) return {error: 'El factor debe estar entre 0 y 1.'};
    return {text: normalized, units};
  }
  function format(units, places) {
    const scale = 10n ** BigInt(places);
    return `${units / scale}.${String(units % scale).padStart(places, '0')}`;
  }
  function ratio(amount, base) {
    if (base === null || base === 0n || amount === null) return '—';
    const numerator = amount * SCALE;
    const rounded = numerator / base + (2n * (numerator % base) >= base ? 1n : 0n);
    return format(rounded, 8); // ROUND_HALF_UP, sin float ni pérdida de enteros grandes.
  }
  function evaluate(values, direct = false) {
    const parsed = values.map(value => parse(value, direct ? 8 : 2, direct ? 1 : 16));
    const base = parsed.slice(0, 12).some(value => value.error) ? null :
      parsed.slice(0, 12).reduce((sum, value) => sum + value.units, 0n);
    const previews = direct ? [] : parsed.map(value => ratio(value.error ? null : value.units, base));
    let rule = '';
    if (base !== null) {
      if (direct && base > SCALE) rule = 'La suma F8–F19 no puede superar 1.';
      if (!direct && base === 0n) rule = 'La base es cero. Revisa los montos F8–F19.';
      if (!direct && base > 999999999999999999n) rule = 'La base supera los 16 enteros y 2 decimales permitidos.';
      if (!direct && base > 0n) {
        parsed.forEach((value, index) => {
          if (!value.error && value.units > base) {
            value.error = 'Este monto produciría un factor mayor que 1.';
            previews[index] = '—';
          }
        });
        if (previews.slice(0, 12).every(value => value !== '—')) {
          const sum = previews.slice(0, 12).reduce((total, value) => total + parse(value, 8, 1).units, 0n);
          if (sum > SCALE) rule = 'La suma F8–F19 supera 1 después del redondeo. Revisa los montos.';
        }
      }
    }
    return {parsed, base, previews, rule};
  }
  // Solo vacíos: devuelve una copia para permitir deshacer sin alterar lo escrito.
  const fillEmpty = values => values.map(value => String(value).trim() === '' ? '0' : value);
  return {parse, format, ratio, evaluate, fillEmpty};
})();
if (typeof module !== 'undefined') module.exports = ManualDecimal;
