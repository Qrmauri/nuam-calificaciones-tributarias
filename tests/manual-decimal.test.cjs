const {test} = require('node:test');
const assert = require('node:assert/strict');
const decimal = require('../static/js/manual-decimal.js');

test('factor de actualización respeta 10 enteros y 8 decimales sin limitarlo a uno', () => {
  assert.equal(decimal.parse('9999999999.99999999', 8, 10).units, 999999999999999999n);
  assert.equal(decimal.parse('0000000000000000000001.00', 8, 10).units, 100000000n);
  assert.ok(decimal.parse('10000000000', 8, 10).error);
  assert.ok(decimal.parse('1.000000001', 8, 10).error);
  assert.ok(decimal.parse('-1', 8, 10).error);
});

test('normaliza solo una coma sin punto y conserva el texto válido para el POST', () => {
  assert.equal(decimal.parse('1234,56').text, '1234.56');
  assert.equal(decimal.parse('1,500').text, '1.500');
  assert.equal(decimal.parse('1.234,56').text, undefined);
  for (const value of ['1,500', '1.500', '1.234,56', '1,234.56', '1,2,3', 'ABC', '1e2', '-1']) {
    assert.ok(decimal.parse(value).error, value);
  }
  for (const value of ['60', '60.00', '+60.00', '.50', ' 60.00 ', '-0.00']) {
    assert.equal(decimal.parse(value).text, value);
  }
});
test('base exacta y ejemplo del informe sin incluir créditos en la base', () => {
  const values = Array(26).fill('0');
  Object.entries({8:'192770580',9:'64161878',11:'111812860',25:'71298705',30:'15837333'}).forEach(([n,v]) => { values[n-8]=v; });
  const result = decimal.evaluate(values);
  assert.equal(result.base, 36874531800n);
  assert.equal(result.rule, '');
  for (const [n,expected] of Object.entries({8:'0.52277431',9:'0.17400052',11:'0.30322517',25:'0.19335488',30:'0.04294924'})) {
    assert.equal(result.previews[n-8], expected);
  }
});
test('HALF_UP en empate y enteros mayores que la precisión de Number', () => {
  assert.equal(decimal.ratio(1n, 200000000n), '0.00000001');
  assert.equal(decimal.ratio(1n, 200000001n), '0.00000000');
  assert.equal(decimal.parse('9999999999999999.99').units, 999999999999999999n);
  assert.equal(decimal.ratio(999999999999999999n,999999999999999999n), '1.00000000');
});
test('base cero, incompleta, precisión inválida y excesos de suma', () => {
  const values = Array(26).fill('0');
  assert.ok(decimal.evaluate(values).previews.every(v=>v==='—'));
  assert.match(decimal.evaluate(values).rule, /cero/);
  values[0]=''; assert.equal(decimal.evaluate(values).base,null);
  values.fill('0'); for (let i=0;i<6;i++) values[i]='1';
  assert.match(decimal.evaluate(values).rule,/redondeo/);
  values.fill('0');values[0]='0.6';values[1]='0.40000001';
  assert.match(decimal.evaluate(values,true).rule,/superar 1/);
  assert.ok(decimal.parse('0.123456789',8,1).error);
  assert.ok(decimal.parse('1.00000001',8,1).error);
});
test('monto que excede la base muestra guion; completar vacíos no altera valores', () => {
  const values=Array(26).fill('0'); values[0]='1';values[17]='2';
  const result=decimal.evaluate(values);
  assert.ok(result.parsed[17].error);assert.equal(result.previews[17],'—');
  const original=['','60','  ','0','0.00',''];
  assert.deepEqual(decimal.fillEmpty(original),['0','60','0','0','0.00','0']);
  assert.deepEqual(original,['','60','  ','0','0.00','']);
});
