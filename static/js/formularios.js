/* Campos [data-solo-numeros]: quita al escribir o pegar todo lo que no sea dígito.
   Es solo ayuda en pantalla; el servidor valida igual (config/validadores.py). */
const SoloNumeros = (() => {
  const limpiar = texto => String(texto).replace(/[^0-9]/g, '');
  function iniciar(doc) {
    doc.addEventListener('input', evento => {
      const el = evento.target;
      if (!el || !el.matches || !el.matches('input[data-solo-numeros]')) return;
      const limpio = limpiar(el.value);
      if (limpio !== el.value) el.value = limpio;
    }, true);  // Captura: limpia antes de que otros scripts validen el valor.
  }
  return {limpiar, iniciar};
})();
if (typeof module !== 'undefined') module.exports = SoloNumeros;
else SoloNumeros.iniciar(document);
