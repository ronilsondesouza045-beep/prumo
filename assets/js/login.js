/* PRUMO — tela de entrada */

(function () {
  'use strict';

  var A = window.PRUMO_AUTH;
  var msgCliente = document.getElementById('msg-cliente');
  var msgEquipe = document.getElementById('msg-equipe');

  function nota(el, texto, ok) {
    el.className = 'note' + (ok ? ' note--ok' : '');
    el.textContent = texto;
  }

  /* volta do GitHub: #gh_token=... */
  (async function () {
    try {
      var s = await A.capturarGithub();
      if (s) {
        location.replace('painel.html');
        return;
      }
    } catch (e) {
      nota(msgEquipe, e.message);
    }
    if (A.sessao()) location.replace('painel.html');
  })();

  document.getElementById('form-codigo').addEventListener('submit', async function (ev) {
    ev.preventDefault();
    var botao = document.getElementById('btn-codigo');
    var campo = document.getElementById('codigo');
    botao.disabled = true;
    botao.textContent = 'Verificando';
    try {
      await A.entrarCodigo(campo.value);
      location.replace('painel.html');
    } catch (e) {
      nota(msgCliente, e.message);
      botao.disabled = false;
      botao.textContent = 'Entrar';
    }
  });

  document.getElementById('btn-github').addEventListener('click', function () {
    try {
      A.entrarGithub();
    } catch (e) {
      nota(msgEquipe, e.message);
    }
  });
})();
