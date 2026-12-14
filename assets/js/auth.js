/* PRUMO — sessão do painel
   Dois caminhos: código de acesso (cliente) e OAuth GitHub (equipe).
   Modo local confere o hash no navegador; modo servidor confere na API. */

(function () {
  'use strict';

  var P = window.PRUMO || {};
  var CHAVE = 'prumo.sessao';

  function apiBase() {
    try { return localStorage.getItem('prumo.api') || P.api || ''; } catch (e) { return P.api || ''; }
  }

  function ler() {
    try { return JSON.parse(sessionStorage.getItem(CHAVE) || 'null'); } catch (e) { return null; }
  }

  function gravar(s) {
    sessionStorage.setItem(CHAVE, JSON.stringify(s));
    return s;
  }

  function limpar() { sessionStorage.removeItem(CHAVE); }

  function sessao() {
    var s = ler();
    if (!s) return null;
    if (s.exp && Date.now() > s.exp) { limpar(); return null; }
    return s;
  }

  function token() {
    var s = sessao();
    return s && s.token ? s.token : null;
  }

  function headers(extra) {
    var h = Object.assign({ 'Content-Type': 'application/json' }, extra || {});
    var t = token();
    if (t) h.Authorization = 'Bearer ' + t;
    return h;
  }

  async function http(path, opcoes) {
    opcoes = opcoes || {};
    var url = apiBase() + path;
    var r = await fetch(url, {
      method: opcoes.method || 'GET',
      headers: headers(opcoes.headers),
      body: opcoes.body ? JSON.stringify(opcoes.body) : undefined
    });
    var texto = await r.text();
    var dado = null;
    try { dado = texto ? JSON.parse(texto) : null; } catch (e) { dado = { erro: texto }; }
    if (!r.ok) {
      var erro = new Error((dado && (dado.detail || dado.erro)) || ('HTTP ' + r.status));
      erro.status = r.status;
      throw erro;
    }
    return dado;
  }

  async function sha256(txt) {
    var buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(txt));
    return Array.from(new Uint8Array(buf)).map(function (b) {
      return b.toString(16).padStart(2, '0');
    }).join('');
  }

  function expiraEm() {
    var horas = (P.auth && P.auth.sessaoHoras) || 12;
    return Date.now() + horas * 3600 * 1000;
  }

  async function entrarCodigo(codigo) {
    var limpo = String(codigo || '').trim();

    if (apiBase()) {
      try {
        var r = await http('/api/auth/login', { method: 'POST', body: { codigo: limpo } });
        return gravar({
          token: r.token,
          usuario: r.usuario || { nome: 'Cliente', nivel: 'cliente' },
          modo: 'servidor',
          exp: r.exp || expiraEm()
        });
      } catch (e) {
        if (e.status === 401) throw new Error('Código recusado.');
        /* 404/405: hospedagem estática sem API (GitHub Pages). Rede fora: idem.
           Qualquer outro erro do servidor sobe — não mascaramos falha de API. */
        if (e.status && e.status !== 404 && e.status !== 405) throw e;
      }
    }

    if (!P.auth || P.auth.modo !== 'local') {
      throw new Error('API indisponível. Configure o endereço em Configuração.');
    }

    var hash = await sha256(limpo);
    if (hash !== P.auth.codigoHash) throw new Error('Código recusado.');

    return gravar({
      token: 'local.' + hash.slice(0, 16),
      usuario: { nome: 'Cliente', nivel: 'cliente' },
      modo: 'local',
      exp: expiraEm()
    });
  }

  function entrarGithub() {
    var worker = (P.auth && P.auth.githubWorker) || '';
    if (!worker) {
      throw new Error('Login GitHub não configurado. Preencha auth.githubWorker em assets/js/config.js.');
    }
    var volta = location.origin + location.pathname.replace('login.html', 'painel.html');
    location.href = worker.replace(/\/$/, '') + '/auth/github/start?redirect=' + encodeURIComponent(volta);
  }

  async function capturarGithub() {
    var m = location.hash.match(/gh_token=([^&]+)/);
    if (!m) return null;
    var t = decodeURIComponent(m[1]);
    history.replaceState(null, '', location.pathname);

    var worker = ((P.auth && P.auth.githubWorker) || '').replace(/\/$/, '');
    var r = await fetch(worker + '/auth/me', { headers: { Authorization: 'Bearer ' + t } });
    if (!r.ok) throw new Error('Token do GitHub inválido.');
    var perfil = await r.json();

    return gravar({
      token: t,
      usuario: { nome: perfil.login, nivel: 'equipe', avatar: perfil.avatar_url },
      modo: 'github',
      exp: expiraEm()
    });
  }

  function exigirSessao() {
    if (!sessao()) {
      location.replace('login.html');
      return null;
    }
    return sessao();
  }

  window.PRUMO_AUTH = {
    apiBase: apiBase,
    http: http,
    sessao: sessao,
    token: token,
    headers: headers,
    entrarCodigo: entrarCodigo,
    entrarGithub: entrarGithub,
    capturarGithub: capturarGithub,
    exigirSessao: exigirSessao,
    sair: limpar,
    sha256: sha256
  };
})();
