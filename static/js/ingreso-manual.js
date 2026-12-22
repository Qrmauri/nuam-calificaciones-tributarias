/* Interacción y vista previa. Django mantiene permisos, cálculo y confirmación. */
(() => {
  const form = document.getElementById('manual-entry');
  if (!form) return;
  const direct = form.dataset.mode === 'FACTORES';
  const factors = [...form.querySelectorAll('[data-factor-field] input')];
  const controls = [...form.elements].filter(el => el.name && !el.disabled &&
    !['hidden', 'submit', 'button'].includes(el.type));
  const values = () => JSON.stringify(controls.map(el => [el.name, el.type === 'checkbox' ? el.checked : el.value]));
  const initial = values();
  let leaving = false, submitted = false, completed = [];
  const touched = new Set();
  const serverErrors = new Map(controls.filter(el => el.getAttribute('aria-invalid') === 'true').map(el =>
    [el, document.getElementById(`${el.id}_error`)?.textContent.trim() || 'Revisa este campo.']));
  const dirty = () => !leaving && (form.dataset.bound === 'true' || values() !== initial);
  const summary = document.getElementById('client-errors');
  const undo = document.getElementById('undo-zeros');
  const status = document.getElementById('zero-status');
  form.noValidate = true;
  window.addEventListener('pageshow', () => { leaving = false; });
  window.addEventListener('beforeunload', event => {
    if (dirty()) { event.preventDefault(); event.returnValue = ''; }
  });
  function reveal(target) {
    const details = target.closest('details');
    if (details) details.open = true;
    target.focus(); target.scrollIntoView({block: 'center'});
  }
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link) return;
    if (link.closest('.manual-errors') && link.hash) {
      const target = document.getElementById(link.hash.slice(1));
      if (target) { event.preventDefault(); reveal(target); }
      return;
    }
    if (link.target === '_blank' || event.ctrlKey || event.metaKey || event.shiftKey ||
      event.altKey || link.getAttribute('href').startsWith('#') || !dirty()) return;
    if (!window.confirm('Vas a perder los valores ingresados. ¿Quieres continuar?')) event.preventDefault();
    else leaving = true;
  });
  function label(el) { return el.labels?.[0]?.textContent.replace(/\s+/g, ' ').trim() || el.name; }
  function validation(normalize = false) {
    const result = ManualDecimal.evaluate(factors.map(el => el.value), direct);
    const errors = new Map();
    factors.forEach((el, index) => {
      const parsed = result.parsed[index];
      if (normalize && parsed.text !== undefined) el.value = parsed.text;
      if (parsed.error) errors.set(el, parsed.error);
      const preview = form.querySelector(`[data-preview="${el.name}"]`);
      if (preview) preview.textContent = result.previews[index];
    });
    controls.filter(el => !factors.includes(el)).forEach(el => {
      if (el.required && !el.value.trim()) errors.set(el, 'Este campo es obligatorio.');
      else if (el.name === 'ejercicio' && !/^[1-9][0-9]{3}$/.test(el.value.trim())) errors.set(el, 'Escribe un año de cuatro dígitos.');
      else if (el.dataset?.soloNumeros && el.value.trim() && !/^[0-9]+$/.test(el.value.trim())) errors.set(el, 'Ingresa solo números, sin signos, puntos ni espacios.');
      else if (el.name === 'fecha_pago' && el.validity.rangeOverflow) errors.set(el, 'La fecha de pago no puede ser posterior a hoy');
      else if (!el.validity.valid) errors.set(el, el.validationMessage);
      else if (el.name === 'factor_actualizacion' && el.value.trim()) {
        const parsed = ManualDecimal.parse(el.value, 8, 10);
        // El servidor exige punto decimal: se normaliza igual que los factores.
        if (normalize && parsed.text !== undefined) el.value = parsed.text.trim();
        if (parsed.error) errors.set(el, parsed.error);
      }
    });
    if (result.rule) errors.set(document.getElementById('factores-base'), result.rule);
    form.querySelectorAll('[data-base]').forEach(el => {
      el.textContent = result.base === null ? '—' : ManualDecimal.format(result.base, direct ? 8 : 2);
    });
    document.getElementById('complete-count').textContent = result.parsed.filter(p => !p.error).length;
    const visible = new Map([...serverErrors, ...[...errors].filter(([el]) => submitted || touched.has(el) || !controls.includes(el))]);
    controls.forEach(el => {
      const message = visible.get(el) || '';
      el.setAttribute('aria-invalid', message ? 'true' : 'false');
      const output = document.getElementById(`${el.id}_client_error`);
      if (output) output.textContent = errors.has(el) && visible.has(el) ? errors.get(el) : '';
      el.closest('.field, .factor-entry')?.classList.toggle('field-invalid', Boolean(message));
    });
    document.getElementById('value-rule-error').textContent = result.rule;
    document.getElementById('error-count').textContent = visible.size;
    return errors;
  }
  function showSummary(errors) {
    const list = summary.querySelector('ul'); list.replaceChildren();
    errors.forEach((message, el) => {
      const li = document.createElement('li'), link = document.createElement('a');
      link.href = `#${el.id}`;
      link.textContent = `${controls.includes(el) ? label(el) + ': ' : ''}${message}`;
      li.append(link); list.append(li);
    });
    summary.hidden = errors.size === 0;
  }
  function clearServerError(el) {
    if (serverErrors.has(el)) touched.add(el);
    serverErrors.delete(el);
    const previous = document.getElementById(`${el.id}_error`);
    if (previous) previous.textContent = '';
    const serverSummary = document.getElementById('manual-errors');
    if (serverSummary) {
      serverSummary.querySelectorAll('li').forEach(item => {
        if (item.querySelector('a')?.getAttribute('href') === `#${el.id}`) item.remove();
      });
      serverSummary.hidden = !serverSummary.querySelector('li');
    }
  }
  // Un monto puede cambiar la base y los errores cruzados de otros factores.
  function clearDependentErrors(el) {
    (factors.includes(el) ? factors : [el]).forEach(clearServerError);
  }
  controls.forEach(el => {
    el.addEventListener('input', () => {
      clearDependentErrors(el);
      completed = completed.filter(field => field !== el); undo.hidden = completed.length === 0;
      const errors = validation(); if (submitted) showSummary(errors);
    });
    el.addEventListener('blur', () => {
      touched.add(el);
      const errors = validation(true); if (submitted) showSummary(errors);
    });
  });
  form.addEventListener('submit', event => {
    submitted = true;
    const errors = validation(true); showSummary(errors);
    if (errors.size) { event.preventDefault(); reveal(errors.keys().next().value); }
    else leaving = true;
  });
  form.querySelector('.manual-fill').hidden = false;
  document.getElementById('fill-zeros').addEventListener('click', () => {
    const empty = factors.filter(el => !el.value.trim());
    if (!empty.length) { status.textContent = 'Todos los campos ya tienen un valor.'; return; }
    if (!window.confirm(`¿Quieres poner 0 en los ${empty.length} campos vacíos? Los valores que ya escribiste se conservarán.`)) return;
    factors.forEach(clearServerError);
    const filled = ManualDecimal.fillEmpty(factors.map(el => el.value));
    empty.forEach(el => {
      el.value = filled[factors.indexOf(el)]; touched.add(el);
    });
    completed = [...new Set([...completed, ...empty])]; undo.hidden = false;
    status.textContent = `${empty.length} campos completados con 0. Puedes deshacer esta acción.`;
    const errors = validation(); if (submitted) showSummary(errors);
  });
  undo.addEventListener('click', () => {
    factors.forEach(clearServerError);
    completed.forEach(el => { if (el.value === '0') el.value = ''; });
    completed = []; undo.hidden = true;
    status.textContent = 'Se deshizo el llenado. Tus valores editados se conservaron.';
    const errors = validation(); if (submitted) showSummary(errors);
  });
  validation();
  const firstServerError = document.querySelector('#manual-errors a[href^="#"]');
  if (firstServerError) {
    const target = document.getElementById(firstServerError.hash.slice(1)); if (target) reveal(target);
  }
})();
