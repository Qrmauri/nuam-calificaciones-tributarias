/* Valida sin transformar el valor escrito o pegado.
   El servidor vuelve a validarlo (config/validadores.py). */
const SoloNumeros = (() => {
  const validar = texto => /^[0-9]*$/.test(String(texto))
    ? '' : 'Usa solo números, sin signos ni separadores.';
  function iniciar(doc) {
    doc.addEventListener('input', evento => {
      const el = evento.target;
      if (!el || !el.matches || !el.matches('input[data-solo-numeros]')) return;
      el.setCustomValidity(validar(el.value));
    }, true);
  }
  return {validar, iniciar};
})();
if (typeof module !== 'undefined') module.exports = SoloNumeros;
else SoloNumeros.iniciar(document);
