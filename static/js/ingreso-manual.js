/* Solo interacción del formulario. Los cálculos y validaciones siguen en Django. */
(() => {
  const form = document.getElementById('manual-entry');
  if (!form) return;
  const controls = [...form.elements].filter(el => el.name && !el.disabled &&
    !['hidden', 'submit', 'button'].includes(el.type));
  const values = () => JSON.stringify(controls.map(el => [el.name,
    el.type === 'checkbox' ? el.checked : el.value]));
  const initial = values();
  const hasReviewedValues = form.dataset.bound === 'true';
  let leaving = false;
  const dirty = () => !leaving && (hasReviewedValues || values() !== initial);
  // Agrupar errores del servidor, conservando las mismas reglas en ambos modos.
  form.noValidate = true;
  form.addEventListener('submit', () => { leaving = true; });
  window.addEventListener('pageshow', () => { leaving = false; });
  window.addEventListener('beforeunload', event => {
    if (!dirty()) return;
    event.preventDefault();
    event.returnValue = '';
  });
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || link.target === '_blank' || event.ctrlKey || event.metaKey ||
      event.shiftKey || event.altKey || link.getAttribute('href').startsWith('#') || !dirty()) return;
    if (!window.confirm('Tienes datos sin guardar. ¿Quieres descartarlos y salir de este formulario?')) {
      event.preventDefault();
    } else {
      leaving = true;
    }
  });
  const summary = document.getElementById('manual-errors');
  if (summary) {
    summary.focus();
    summary.addEventListener('click', event => {
      const link = event.target.closest('a[href^="#"]');
      if (!link) return;
      const target = document.getElementById(link.getAttribute('href').slice(1));
      if (target) {
        event.preventDefault();
        const section = target.closest('details');
        if (section) section.open = true;
        target.focus();
        target.scrollIntoView({block: 'center'});
      }
    });
  }
  const tools = form.querySelector('.manual-fill');
  const fill = document.getElementById('fill-zeros');
  const undo = document.getElementById('undo-zeros');
  const status = document.getElementById('zero-status');
  const factors = [...form.querySelectorAll('[data-factor-field] input')].filter(el => !el.disabled);
  let completed = [];
  tools.hidden = false;
  fill.addEventListener('click', () => {
    const empty = factors.filter(el => el.value.trim() === '');
    if (!empty.length) {
      status.textContent = 'Todos los campos ya tienen un valor.';
      return;
    }
    if (!window.confirm(`¿Quieres poner 0 en los ${empty.length} campos vacíos? Los valores que ya escribiste se conservarán.`)) return;
    // Nunca reemplaza valores escritos ni completa los factores bloqueados.
    completed = [...new Set([...completed, ...empty])];
    empty.forEach(el => { el.value = '0'; });
    undo.hidden = false;
    status.textContent = `${empty.length} campos completados con 0. Revisa los valores antes de continuar.`;
  });
  // Un valor tocado después deja de pertenecer a la acción de completar ceros.
  factors.forEach(el => el.addEventListener('input', () => {
    completed = completed.filter(field => field !== el);
    undo.hidden = completed.length === 0;
  }));
  undo.addEventListener('click', () => {
    let count = 0;
    completed.forEach(el => { if (el.value === '0') { el.value = ''; count++; } });
    completed = [];
    undo.hidden = true;
    status.textContent = `Se deshizo el llenado de ${count} campos. Tus valores editados se conservaron.`;
  });
})();
