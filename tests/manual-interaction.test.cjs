const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const decimal = require('../static/js/manual-decimal.js');

// DOM mínimo para ejecutar los eventos del script real, sin dependencias nuevas.
// `aceptar` decide la respuesta de window.confirm; `preguntas` guarda cada mensaje mostrado.
function fixture(serverField, {aceptar = true} = {}) {
  const preguntas = [];
  const nodes = new Map();
  function element(id, properties = {}) {
    const attributes = new Map(), listeners = new Map();
    const el = {id, textContent: '', hidden: false, ...properties,
      getAttribute: key => attributes.get(key),
      setAttribute: (key, value) => attributes.set(key, value),
      addEventListener: (event, callback) => listeners.set(event, callback),
      dispatch: event => listeners.get(event)?.({}),
      closest: () => ({classList: {toggle() {}}}),
    };
    nodes.set(id, el);
    return el;
  }
  const factors = Array.from({length: 26}, (_, index) => element(`id_f${index + 8}`, {
    name: `f${index + 8}`, type: 'text', value: index === 0 ? '60' : index === 1 ? '40' : index === 17 ? '150' : '0',
    required: true, validity: {valid: true},
  }));
  const update = element('id_factor_actualizacion', {
    name: 'factor_actualizacion', type: 'number', value: '0', validity: {valid: true},
  });
  const controls = [...factors, update];
  controls.forEach(el => {
    element(`${el.id}_error`);
    element(`${el.id}_client_error`);
  });
  const server = nodes.get(serverField);
  server.setAttribute('aria-invalid', 'true');
  nodes.get(`${serverField}_error`).textContent = 'Error del servidor';
  let items = [{querySelector: () => ({getAttribute: () => `#${serverField}`}), remove() { items = []; }}];
  const summary = element('manual-errors', {
    querySelectorAll: () => [...items], querySelector: () => items[0] || null,
  });
  const form = element('manual-entry', {
    elements: controls, dataset: {mode: 'MONTOS', bound: 'true'},
    querySelectorAll: selector => selector === '[data-factor-field] input' ? factors : [],
    querySelector: selector => selector === '.manual-fill' ? {} : null,
  });
  for (const id of ['client-errors', 'undo-zeros', 'zero-status', 'complete-count', 'error-count', 'value-rule-error', 'fill-zeros', 'factores-base']) element(id);
  const document = {getElementById: id => nodes.get(id) || null, querySelector: () => null, addEventListener() {}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../static/js/ingreso-manual.js'), 'utf8'), {
    document, ManualDecimal: decimal,
    window: {addEventListener() {}, confirm: mensaje => { preguntas.push(mensaje); return aceptar; }},
  });
  return {nodes, factors, update, summary, form, preguntas};
}

test('cambiar la base elimina un error cruzado obsoleto y su entrada del resumen', () => {
  const {nodes, factors, summary} = fixture('id_f25');
  assert.equal(nodes.get('id_f25').getAttribute('aria-invalid'), 'true');
  factors[0].value = '160';
  factors[0].dispatch('input');
  assert.equal(nodes.get('id_f25').getAttribute('aria-invalid'), 'false');
  assert.equal(nodes.get('id_f25_error').textContent, '');
  assert.equal(nodes.get('error-count').textContent, 0);
  assert.equal(summary.hidden, true);
});

test('corregir un dato quita su error del resumen y aplica el límite de actualización', () => {
  const {nodes, factors, update, summary} = fixture('id_factor_actualizacion');
  factors[17].value = '0';
  update.value = '10000000000';
  update.dispatch('input');
  assert.equal(summary.hidden, true);
  assert.equal(update.getAttribute('aria-invalid'), 'true');
  assert.match(nodes.get('id_factor_actualizacion_client_error').textContent, /10 dígitos enteros/);
  update.value = '9999999999.99999999';
  update.dispatch('input');
  assert.equal(update.getAttribute('aria-invalid'), 'false');
  assert.equal(nodes.get('error-count').textContent, 0);
});

// UI-01 (issue #14): botón "Completar vacíos con 0" y su deshacer.
function conVacios(opciones) {
  const datos = fixture('id_factor_actualizacion', opciones);
  const vacios = [2, 3, 4, 5].map(index => datos.factors[index]);
  vacios.forEach(el => { el.value = ''; });
  datos.nodes.get('undo-zeros').hidden = true;
  return {...datos, vacios};
}

test('completar vacíos: al aceptar llena solo los vacíos y conserva lo escrito', () => {
  const {nodes, factors, vacios, preguntas} = conVacios({aceptar: true});
  nodes.get('fill-zeros').dispatch('click');
  assert.equal(preguntas.length, 1);
  assert.match(preguntas[0], /4 campos vacíos/);
  vacios.forEach(el => assert.equal(el.value, '0'));
  assert.deepEqual([factors[0].value, factors[1].value, factors[17].value], ['60', '40', '150']);
  assert.equal(nodes.get('undo-zeros').hidden, false);
  assert.match(nodes.get('zero-status').textContent, /4 campos completados con 0/);
});

test('completar vacíos: al cancelar no cambia ningún valor', () => {
  const {nodes, factors, vacios, preguntas} = conVacios({aceptar: false});
  const antes = factors.map(el => el.value);
  nodes.get('fill-zeros').dispatch('click');
  assert.equal(preguntas.length, 1);
  assert.deepEqual(factors.map(el => el.value), antes);
  vacios.forEach(el => assert.equal(el.value, ''));
  assert.equal(nodes.get('undo-zeros').hidden, true);
  assert.equal(nodes.get('zero-status').textContent, '');
});

test('deshacer vacía solo lo que llenó el botón y conserva lo editado después', () => {
  const {nodes, factors, vacios} = conVacios({aceptar: true});
  nodes.get('fill-zeros').dispatch('click');
  assert.deepEqual(vacios.map(el => el.value), ['0', '0', '0', '0']);
  vacios[1].value = '5'; vacios[1].dispatch('input');
  vacios[2].value = '0'; vacios[2].dispatch('input');
  nodes.get('undo-zeros').dispatch('click');
  assert.deepEqual(vacios.map(el => el.value), ['', '5', '0', '']);
  assert.deepEqual([factors[0].value, factors[1].value, factors[17].value], ['60', '40', '150']);
  assert.equal(nodes.get('undo-zeros').hidden, true);
  assert.match(nodes.get('zero-status').textContent, /Se deshizo el llenado/);
});

test('completar vacíos sin campos vacíos no pide confirmación', () => {
  const {nodes, factors, preguntas} = fixture('id_factor_actualizacion', {aceptar: true});
  const antes = factors.map(el => el.value);
  nodes.get('fill-zeros').dispatch('click');
  assert.equal(preguntas.length, 0);
  assert.deepEqual(factors.map(el => el.value), antes);
  assert.equal(nodes.get('zero-status').textContent, 'Todos los campos ya tienen un valor.');
});

test('una fecha sobre el máximo muestra el mismo mensaje que el servidor', () => {
  const {nodes, update} = fixture('id_factor_actualizacion');
  Object.assign(update, {name: 'fecha_pago', type: 'date', value: '2999-01-01',
    validity: {valid: false, rangeOverflow: true}, validationMessage: 'Mensaje del navegador'});
  update.dispatch('input');
  assert.equal(nodes.get('id_factor_actualizacion_client_error').textContent, 'La fecha de pago no puede ser posterior a hoy');
});
