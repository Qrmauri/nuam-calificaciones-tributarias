/* Atajos de teclado entre pantallas. Las URL vienen de enlaces [data-atajo] que el
   servidor dibuja según el rol; cada vista igual valida el permiso. */
const Atajos = (() => {
  const CAMPOS = new Set(['INPUT', 'TEXTAREA', 'SELECT']);

  function enCampoDeTexto(el) {
    return !!el && (CAMPOS.has(el.tagName) || el.isContentEditable === true);
  }

  // Alt+número usa event.code (en Mac, Option+número escribe otro carácter).
  // Con Ctrl no se activa: en teclados en español AltGr llega como Ctrl+Alt.
  function accion(evento, escribiendo) {
    if (evento.ctrlKey || evento.metaKey || evento.repeat) return null;
    if (evento.altKey) {
      const numero = /^Digit([1-9])$/.exec(evento.code || '');
      if (numero) return {tipo: 'ir', clave: numero[1]};
      if (evento.key === '/' || evento.key === '?' || evento.code === 'Slash') return {tipo: 'ayuda'};
      return null;
    }
    if (evento.key === '?' && !escribiendo) return {tipo: 'ayuda'};
    return null;
  }

  function destinos(raiz) {
    const mapa = {};
    raiz.querySelectorAll('a[data-atajo]').forEach(enlace => {
      const clave = enlace.dataset.atajo;
      if (!(clave in mapa)) mapa[clave] = enlace.href;
    });
    return mapa;
  }

  function iniciar(doc, win) {
    const ayuda = doc.getElementById('atajos-ayuda');
    const abrir = doc.getElementById('atajos-abrir');
    const mapa = destinos(doc);
    let anterior = null;

    function mostrarAyuda() {
      if (!ayuda || ayuda.open) return;
      anterior = doc.activeElement;
      ayuda.showModal();
    }
    if (ayuda) {
      // Esc lo cierra el <dialog> nativo; al cerrar, el foco vuelve a donde estaba.
      ayuda.addEventListener('close', () => {
        if (anterior && typeof anterior.focus === 'function') anterior.focus();
        anterior = null;
      });
      ayuda.querySelectorAll('[data-cerrar]').forEach(boton => boton.addEventListener('click', () => ayuda.close()));
    }
    if (abrir) {
      abrir.hidden = false;
      abrir.addEventListener('click', mostrarAyuda);
    }
    doc.addEventListener('keydown', evento => {
      const resultado = accion(evento, enCampoDeTexto(evento.target));
      if (!resultado) return;
      if (resultado.tipo === 'ayuda') {
        evento.preventDefault();
        mostrarAyuda();
      } else if (mapa[resultado.clave]) {
        evento.preventDefault();
        win.location.assign(mapa[resultado.clave]);
      }
    });
  }

  return {accion, destinos, enCampoDeTexto, iniciar};
})();
if (typeof module !== 'undefined') module.exports = Atajos;
else Atajos.iniciar(document, window);
