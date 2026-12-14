/* PRUMO — status da ponte de WhatsApp
   O evento vem da ponte Baileys via API. Aqui só lemos o último estado. */

(function () {
  'use strict';

  var A = window.PRUMO_AUTH;

  async function ultimoSinal(alvoId) {
    var q = '/api/eventos?limit=1&tipo=presence';
    if (alvoId) q += '&alvo_id=' + encodeURIComponent(alvoId);
    var lista = await A.http(q);
    return Array.isArray(lista) && lista.length ? lista[0] : null;
  }

  function descrever(ev) {
    if (!ev) return { texto: 'sem sinal', hora: 'nenhuma leitura' };
    var estado = (ev.payload && ev.payload.estado) || 'desconhecido';
    var mapa = {
      available: 'online',
      unavailable: 'offline',
      composing: 'digitando',
      sem_sinal: 'sem sinal'
    };
    var hora = new Date(ev.criado_em || Date.now());
    return {
      texto: mapa[estado] || estado,
      hora: hora.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    };
  }

  window.PRUMO_WA = { ultimoSinal: ultimoSinal, descrever: descrever };
})();
