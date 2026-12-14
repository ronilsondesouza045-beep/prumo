/* PRUMO — cliente do Instagram
   Fala com o nosso servidor, que fala com a Graph API oficial.
   Token nunca chega ao navegador. */

(function () {
  'use strict';

  var A = window.PRUMO_AUTH;

  async function lerPerfil(usuario) {
    var nome = String(usuario || '').replace(/^@/, '').trim();
    if (!nome) throw new Error('Informe o @ do perfil.');
    return A.http('/api/ig/' + encodeURIComponent(nome));
  }

  function resumo(d) {
    if (!d) return '';
    var linhas = [];
    linhas.push('@' + (d.username || '—') + (d.name ? ' · ' + d.name : ''));
    if (d.biography) linhas.push(d.biography);
    linhas.push('seguidores: ' + (d.followers_count ?? '—'));
    linhas.push('posts: ' + (d.media_count ?? '—'));
    if (d.fonte) linhas.push('fonte: ' + d.fonte);
    return linhas.join('\n');
  }

  window.PRUMO_IG = { lerPerfil: lerPerfil, resumo: resumo };
})();
