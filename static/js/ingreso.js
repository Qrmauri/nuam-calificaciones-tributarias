// «Completar vacíos con 0» del ingreso manual. Toda validación ocurre en el servidor.
(function () {
  var boton = document.querySelector("[data-completar-ceros]");
  var aviso = document.querySelector("[data-completar-aviso]");
  var valores = document.querySelector("[data-valores]");
  if (!boton || !aviso || !valores) return;

  // El botón nace oculto: sin JavaScript no se ofrece algo que no funcionaría.
  boton.hidden = false;
  boton.addEventListener("click", function () {
    var completados = 0;
    valores.querySelectorAll("input").forEach(function (campo) {
      // Un número mal escrito también informa value vacío; badInput evita borrarlo.
      if (campo.matches(":disabled") || campo.readOnly || campo.value !== "" || campo.validity.badInput) return;
      campo.value = "0";
      completados += 1;
    });
    if (!completados) aviso.textContent = "No hay valores vacíos por completar.";
    else if (completados === 1) aviso.textContent = "Se completó 1 valor con 0. Revísalo antes de continuar.";
    else aviso.textContent = "Se completaron " + completados + " valores con 0. Revísalos antes de continuar.";
  });
})();
