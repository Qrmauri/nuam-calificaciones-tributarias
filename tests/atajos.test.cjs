const {test} = require('node:test');
const assert = require('node:assert/strict');
const Atajos = require('../static/js/atajos.js');
const SoloNumeros = require('../static/js/formularios.js');

const tecla = props => ({ctrlKey: false, metaKey: false, altKey: false, repeat: false, key: '', code: '', ...props});

test('Alt+número navega usando event.code, también en Mac', () => {
  assert.deepEqual(Atajos.accion(tecla({altKey: true, code: 'Digit2', key: '2'}), false), {tipo: 'ir', clave: '2'});
  assert.deepEqual(Atajos.accion(tecla({altKey: true, code: 'Digit3', key: '£'}), true), {tipo: 'ir', clave: '3'});
});

test('Ctrl, AltGr (Ctrl+Alt), Meta y la repetición no disparan atajos', () => {
  assert.equal(Atajos.accion(tecla({ctrlKey: true, code: 'Digit1'}), false), null);
  assert.equal(Atajos.accion(tecla({ctrlKey: true, altKey: true, code: 'Digit2', key: '@'}), false), null);
  assert.equal(Atajos.accion(tecla({metaKey: true, altKey: true, code: 'Digit1'}), false), null);
  assert.equal(Atajos.accion(tecla({altKey: true, code: 'Digit1', repeat: true}), false), null);
});

test('la ayuda abre con Alt+/ y con ? solo fuera de un campo', () => {
  assert.deepEqual(Atajos.accion(tecla({altKey: true, key: '/'}), true), {tipo: 'ayuda'});
  assert.deepEqual(Atajos.accion(tecla({key: '?'}), false), {tipo: 'ayuda'});
  assert.equal(Atajos.accion(tecla({key: '?'}), true), null);
  assert.equal(Atajos.accion(tecla({key: '2'}), false), null);
});

test('los destinos salen de los enlaces del servidor y gana el primero', () => {
  const enlaces = [{dataset: {atajo: '2'}, href: '/calificaciones/'}, {dataset: {atajo: '2'}, href: '/otro/'},
    {dataset: {atajo: '1'}, href: '/cuenta/'}];
  assert.deepEqual(Atajos.destinos({querySelectorAll: () => enlaces}), {'2': '/calificaciones/', '1': '/cuenta/'});
});

test('solo números quita letras, signos y espacios', () => {
  assert.equal(SoloNumeros.limpiar('20a6'), '206');
  assert.equal(SoloNumeros.limpiar(' -1.5e3 '), '153');
  assert.equal(SoloNumeros.limpiar('0007'), '0007');
});
