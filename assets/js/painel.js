/* PRUMO — painel operacional */

(function () {
  'use strict';

  var A = window.PRUMO_AUTH;
  var S = A.exigirSessao();
  if (!S) return;

  var DEMO = new URLSearchParams(location.search).has('demo');
  var estado = { alvos: [], eventos: [], laudos: [], online: false };
  var timer = null;

  var $ = function (id) { return document.getElementById(id); };
  var esc = function (v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  var hora = function (iso) {
    var d = iso ? new Date(iso) : new Date();
    return d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  };
  var dia = function (iso) {
    if (!iso) return '—';
    return new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' });
  };
  var nota = function (el, texto, tipo) {
    el.className = 'p-note' + (tipo ? ' p-note--' + tipo : '');
    el.textContent = texto;
    el.classList.remove('p-hidden');
  };

  /* ---------- demo ---------- */
  function demo() {
    var agora = Date.now();
    return {
      alvos: [
        { id: 'dm1', tipo: 'whatsapp', valor: '+5511987654321', rotulo: 'Caso 042 — sócio', criado_em: new Date(agora - 864e5 * 4).toISOString() },
        { id: 'dm2', tipo: 'instagram', valor: '@estudio.norte', rotulo: 'Caso 042 — perfil público', criado_em: new Date(agora - 864e5 * 2).toISOString() },
        { id: 'dm3', tipo: 'email', valor: 'contato@dominio.com.br', rotulo: 'Caso 044 — vínculo', criado_em: new Date(agora - 36e5 * 6).toISOString() }
      ],
      eventos: [
        { id: 'e1', alvo_id: 'dm1', tipo: 'presence', payload: { estado: 'available' }, criado_em: new Date(agora - 12e4).toISOString(), hash: '9f3a…b71c' },
        { id: 'e2', alvo_id: 'dm1', tipo: 'presence', payload: { estado: 'unavailable', ultimo_visto: agora - 6e5 }, criado_em: new Date(agora - 3.6e6).toISOString(), hash: '4c02…e8aa' },
        { id: 'e3', alvo_id: 'dm2', tipo: 'perfil', payload: { username: 'estudio.norte', followers_count: 4821 }, criado_em: new Date(agora - 7.2e6).toISOString(), hash: 'a19d…0f32' },
        { id: 'e4', alvo_id: 'dm1', tipo: 'presence', payload: { estado: 'available' }, criado_em: new Date(agora - 9e6).toISOString(), hash: '77be…c410' },
        { id: 'e5', alvo_id: 'dm3', tipo: 'vinculo', payload: { site: 'instagram', achado: true }, criado_em: new Date(agora - 1.08e7).toISOString(), hash: 'e0aa…93b7' }
      ],
      laudos: [
        { id: 'l1', titulo: 'Dossiê de identidade digital', alvo_id: 'dm1', criado_em: new Date(agora - 864e5).toISOString(), url: '#' }
      ]
    };
  }

  /* ---------- render ---------- */
  function renderAlvos() {
    var tb = $('tbodyAlvos');
    $('navAlvos').textContent = estado.alvos.length;
    $('stAlvos').textContent = estado.alvos.length;

    if (!estado.alvos.length) {
      tb.innerHTML = '<tr><td colspan="5" class="p-empty">Nenhum alvo cadastrado.</td></tr>';
      return;
    }

    tb.innerHTML = estado.alvos.map(function (a) {
      var tagCls = a.tipo === 'whatsapp' ? 'tag--wa' : (a.tipo === 'instagram' ? 'tag--ig' : '');
      var acao = a.tipo === 'instagram'
        ? '<button class="p-btn p-btn--ghost" data-ig="' + esc(a.valor) + '">ler perfil</button> '
        : '';
      return '<tr>' +
        '<td class="mono" style="padding-left:18px">' + esc(a.valor) + '</td>' +
        '<td><span class="tag ' + tagCls + '">' + esc(a.tipo) + '</span></td>' +
        '<td>' + esc(a.rotulo || '—') + '</td>' +
        '<td class="mono">' + dia(a.criado_em) + '</td>' +
        '<td style="text-align:right;padding-right:18px">' + acao +
        '<button class="p-btn p-btn--ghost" data-remover="' + esc(a.id) + '">remover</button></td>' +
        '</tr>';
    }).join('');

    tb.querySelectorAll('[data-remover]').forEach(function (b) {
      b.addEventListener('click', function () { removerAlvo(b.dataset.remover); });
    });
    tb.querySelectorAll('[data-ig]').forEach(function (b) {
      b.addEventListener('click', function () { lerPerfil(b.dataset.ig); });
    });
  }

  function renderEventos() {
    var ol = $('logEventos');
    $('navEventos').textContent = estado.eventos.length;

    var dia24 = Date.now() - 864e5;
    var recentes = estado.eventos.filter(function (e) {
      return new Date(e.criado_em).getTime() > dia24;
    }).length;
    $('stEventos').textContent = recentes;

    if (!estado.eventos.length) {
      ol.innerHTML = '<li class="p-empty" style="grid-template-columns:1fr;text-align:center">Aguardando a ponte do WhatsApp e a API.</li>';
      return;
    }

    var alvoPorId = {};
    estado.alvos.forEach(function (a) { alvoPorId[a.id] = a.valor; });

    ol.innerHTML = estado.eventos.slice(0, 80).map(function (e) {
      var p = e.payload || {};
      var valor = p.estado || p.username || p.site || p.detalhe || '—';
      var classe = p.estado === 'available' ? 'ok' : (p.estado === 'unavailable' ? 'warn' : '');
      return '<li>' +
        '<time>' + hora(e.criado_em) + '</time>' +
        '<span class="k">' + esc(e.tipo) + '</span>' +
        '<span class="v"><span class="' + classe + '">' + esc(valor) + '</span> · ' +
        esc(alvoPorId[e.alvo_id] || e.alvo_id) +
        ' <span style="opacity:.4">#' + esc((e.hash || '').slice(0, 8)) + '</span></span>' +
        '</li>';
    }).join('');

    var ultimo = estado.eventos.find(function (e) { return e.tipo === 'presence'; });
    if (ultimo) {
      var d = window.PRUMO_WA.descrever(ultimo);
      $('stSinal').textContent = d.texto;
      $('stSinalHora').textContent = 'leitura às ' + hora(ultimo.criado_em);
    } else {
      $('stSinal').textContent = '—';
      $('stSinalHora').textContent = 'sem leitura';
    }
  }

  function renderLaudos() {
    var tb = $('tbodyLaudos');
    $('navLaudos').textContent = estado.laudos.length;
    $('stLaudos').textContent = estado.laudos.length;

    var sel = $('laudoAlvo');
    sel.innerHTML = estado.alvos.map(function (a) {
      return '<option value="' + esc(a.id) + '">' + esc(a.valor + ' · ' + (a.rotulo || a.tipo)) + '</option>';
    }).join('');

    if (!estado.laudos.length) {
      tb.innerHTML = '<tr><td colspan="4" class="p-empty">Nenhum laudo emitido.</td></tr>';
      return;
    }

    var alvoPorId = {};
    estado.alvos.forEach(function (a) { alvoPorId[a.id] = a.valor; });

    tb.innerHTML = estado.laudos.map(function (l) {
      return '<tr>' +
        '<td style="padding-left:18px">' + esc(l.titulo) + '</td>' +
        '<td class="mono">' + esc(alvoPorId[l.alvo_id] || l.alvo_id) + '</td>' +
        '<td class="mono">' + dia(l.criado_em) + '</td>' +
        '<td style="text-align:right;padding-right:18px"><button class="p-btn p-btn--ghost" data-laudo="' + esc(l.id) + '">abrir</button></td>' +
        '</tr>';
    }).join('');

    tb.querySelectorAll('[data-laudo]').forEach(function (b) {
      b.addEventListener('click', function () {
        var l = estado.laudos.find(function (x) { return x.id === b.dataset.laudo; });
        if (l && l.url && l.url !== '#') window.open(l.url, '_blank');
      });
    });
  }

  function renderTudo() {
    renderAlvos();
    renderEventos();
    renderLaudos();
  }

  /* ---------- ações ---------- */
  async function carregar() {
    if (DEMO) {
      var d = demo();
      estado.alvos = d.alvos;
      estado.eventos = d.eventos;
      estado.laudos = d.laudos;
      estado.online = true;
      $('demoBanner').classList.remove('p-hidden');
      marcarOnline(true, 'demo');
      renderTudo();
      return;
    }

    try {
      var res = await Promise.all([
        A.http('/api/alvos'),
        A.http('/api/eventos?limit=200'),
        A.http('/api/laudos')
      ]);
      estado.alvos = res[0] || [];
      estado.eventos = res[1] || [];
      estado.laudos = res[2] || [];
      estado.online = true;
      marcarOnline(true, 'operando');
      renderTudo();
    } catch (e) {
      estado.online = false;
      marcarOnline(false, 'offline');
      if (e.status === 401) { A.sair(); location.replace('login.html'); return; }
      nota($('msgAlvo'), 'API não respondeu em ' + (A.apiBase() || 'mesma origem') + '. Suba o servidor ou ajuste o endereço em Configuração.', 'warn');
    }
  }

  function marcarOnline(ok, texto) {
    $('apiDot').className = 'dot' + (ok ? '' : ' off');
    $('apiText').textContent = texto;
    $('sideApi').textContent = 'API · ' + texto;
  }

  async function adicionarAlvo(ev) {
    ev.preventDefault();
    var msg = $('msgAlvo');
    var corpo = {
      tipo: $('tipoAlvo').value,
      valor: $('valorAlvo').value.trim(),
      rotulo: $('rotuloAlvo').value.trim()
    };
    if (!corpo.valor) return;

    if (DEMO) {
      estado.alvos.push({ id: 'dm' + Date.now(), criado_em: new Date().toISOString(), rotulo: corpo.rotulo, tipo: corpo.tipo, valor: corpo.valor });
      $('valorAlvo').value = '';
      $('rotuloAlvo').value = '';
      nota(msg, 'Alvo adicionado no modo demonstração (não gravado).', 'ok');
      renderTudo();
      return;
    }

    try {
      var r = await A.http('/api/alvos', { method: 'POST', body: corpo });
      estado.alvos.push(r);
      $('valorAlvo').value = '';
      $('rotuloAlvo').value = '';
      nota(msg, 'Alvo na fila. A ponte do WhatsApp assina presença em até 2 minutos.', 'ok');
      renderTudo();
    } catch (e) {
      nota(msg, 'Falha ao adicionar: ' + e.message, 'warn');
    }
  }

  async function removerAlvo(id) {
    if (DEMO) {
      estado.alvos = estado.alvos.filter(function (a) { return a.id !== id; });
      estado.eventos = estado.eventos.filter(function (e) { return e.alvo_id !== id; });
      renderTudo();
      return;
    }
    try {
      await A.http('/api/alvos/' + encodeURIComponent(id), { method: 'DELETE' });
      estado.alvos = estado.alvos.filter(function (a) { return a.id !== id; });
      renderTudo();
    } catch (e) {
      nota($('msgAlvo'), 'Falha ao remover: ' + e.message, 'warn');
    }
  }

  async function lerPerfil(usuario) {
    var caixa = garantirCaixa();
    caixa.classList.remove('p-hidden');
    caixa.querySelector('.p-card__body').innerHTML = '<div class="p-empty">consultando a API oficial…</div>';

    if (DEMO) {
      caixa.querySelector('.p-card__body').innerHTML =
        '<dl class="p-kv"><dt>username</dt><dd>@' + esc(usuario.replace('@', '')) + '</dd>' +
        '<dt>seguidores</dt><dd>4.821</dd><dt>posts</dt><dd>318</dd>' +
        '<dt>fonte</dt><dd>Business Discovery · modo demonstração</dd></dl>';
      return;
    }

    try {
      var d = await window.PRUMO_IG.lerPerfil(usuario);
      var linhas = [
        ['username', '@' + (d.username || '—')],
        ['nome', d.name || '—'],
        ['bio', d.biography || '—'],
        ['seguidores', d.followers_count != null ? d.followers_count : '—'],
        ['posts', d.media_count != null ? d.media_count : '—'],
        ['fonte', d.fonte || 'graph.facebook.com']
      ];
      caixa.querySelector('.p-card__body').innerHTML = '<dl class="p-kv">' + linhas.map(function (l) {
        return '<dt>' + esc(l[0]) + '</dt><dd>' + esc(l[1]) + '</dd>';
      }).join('') + '</dl>';
    } catch (e) {
      caixa.querySelector('.p-card__body').innerHTML =
        '<div class="p-note">' + esc(e.message) + '</div>';
    }
  }

  function garantirCaixa() {
    var caixa = $('caixaPerfil');
    if (caixa) return caixa;

    caixa = document.createElement('div');
    caixa.id = 'caixaPerfil';
    caixa.className = 'p-card';
    caixa.style.marginTop = '24px';
    caixa.innerHTML =
      '<div class="p-card__head"><h2>Perfil lido</h2><div class="right">' +
      '<button class="p-btn p-btn--ghost" id="fecharCaixa">fechar</button></div></div>' +
      '<div class="p-card__body"></div>';
    $('view-alvos').appendChild(caixa);
    caixa.querySelector('#fecharCaixa').addEventListener('click', function () {
      caixa.classList.add('p-hidden');
    });
    return caixa;
  }

  async function emitirLaudo(ev) {
    ev.preventDefault();
    var msg = $('msgLaudo');
    var alvoId = $('laudoAlvo').value;
    var titulo = $('laudoTitulo').value.trim() || 'Dossiê';

    if (!alvoId) { nota(msg, 'Cadastre um alvo antes de emitir.', 'warn'); return; }

    if (DEMO) {
      estado.laudos.unshift({ id: 'l' + Date.now(), titulo: titulo, alvo_id: alvoId, criado_em: new Date().toISOString(), url: '#' });
      nota(msg, 'Laudo simulado. No modo real, o PDF é gravado com hash por evidência.', 'ok');
      renderTudo();
      return;
    }

    try {
      var r = await A.http('/api/laudos', { method: 'POST', body: { alvo_id: alvoId, titulo: titulo } });
      estado.laudos.unshift(r);
      nota(msg, 'Laudo emitido.', 'ok');
      renderTudo();
      if (r.url) window.open(r.url, '_blank');
    } catch (e) {
      nota(msg, 'Falha ao emitir: ' + e.message, 'warn');
    }
  }

  async function testarApi() {
    var out = $('cfgOut');
    var base = $('cfgApi').value.trim();
    localStorage.setItem('prumo.api', base);
    out.classList.remove('p-hidden');
    out.textContent = 'testando ' + (base || 'mesma origem') + '…';
    try {
      var r = await fetch((base || '') + '/api/health');
      var j = await r.json();
      out.className = 'p-note p-note--ok';
      out.textContent = 'API responde: ' + (j.status || 'ok') + ' · versão ' + (j.versao || '—') + (j.instagram ? ' · Instagram: ' + j.instagram : '') + (j.whatsapp ? ' · WhatsApp: ' + j.whatsapp : '');
    } catch (e) {
      out.className = 'p-note';
      out.textContent = 'Sem resposta em ' + (base || 'mesma origem') + '. Confira se o uvicorn está de pé.';
    }
  }

  async function testarTelegram() {
    var out = $('cfgOut');
    out.classList.remove('p-hidden');
    try {
      var r = await A.http('/api/telegram/test', { method: 'POST' });
      out.className = 'p-note p-note--ok';
      out.textContent = 'Mensagem enviada' + (r.chat ? ' para ' + r.chat : '') + '.';
    } catch (e) {
      out.className = 'p-note';
      out.textContent = 'Telegram: ' + e.message;
    }
  }

  /* ---------- pivô ---------- */
  function renderPivo(d) {
    var sinais = d.sinais || [];
    var linhas = sinais.map(function (s) {
      var marca = s.presente === true ? 'sim' : (s.presente === false ? 'não' : '—');
      var cor = s.presente === true ? 'ok' : (s.presente === false ? 'warn' : '');
      var link = s.url
        ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener" style="text-decoration:underline">abrir</a>'
        : '—';
      return '<tr>' +
        '<td style="padding-left:14px">' + esc(s.fonte) +
        (s.derivado ? ' <span class="p-badge">derivado</span>' : '') + '</td>' +
        '<td><span class="' + cor + '">' + marca + '</span></td>' +
        '<td class="mono">' + esc(s.detalhe || '') + '</td>' +
        '<td class="mono">' + (s.confianca ? Number(s.confianca).toFixed(2) : '—') + '</td>' +
        '<td style="text-align:right;padding-right:14px">' + link + '</td>' +
        '</tr>';
    }).join('');

    var r = d.resumo || {};
    $('resPivo').innerHTML =
      '<div class="p-note" style="margin-bottom:14px">' + esc(d.valor) + ' · ' +
      (r.encontrados || 0) + ' presentes · ' + (r.ausentes || 0) + ' ausentes · ' +
      (r.indeterminados || 0) + ' sem resposta</div>' +
      '<table class="p-table"><thead><tr><th style="padding-left:14px">Fonte</th><th>Sinal</th>' +
      '<th>Detalhe</th><th>Conf.</th><th></th></tr></thead><tbody>' +
      (linhas || '<tr><td colspan="5" class="p-empty">Nenhum sinal.</td></tr>') +
      '</tbody></table>' +
      (d.nota ? '<div class="p-note" style="margin-top:14px">' + esc(d.nota) + '</div>' : '') +
      '<div style="margin-top:14px"><button class="p-btn" id="btnSalvarPivo">Salvar como alvo</button></div>';

    var salvar = $('btnSalvarPivo');
    if (salvar) salvar.addEventListener('click', function () {
      var mapa = { telefone: 'whatsapp', email: 'email', username: 'username' };
      $('tipoAlvo').value = mapa[d.tipo] || 'instagram';
      $('valorAlvo').value = d.valor;
      document.querySelector('.p-nav a[data-view="alvos"]').click();
      $('rotuloAlvo').focus();
    });
  }

  async function consultarPivo(ev) {
    ev.preventDefault();
    var msg = $('msgPivo');
    var tipo = $('pivoTipo').value;
    var valor = $('pivoValor').value.trim();
    if (!valor) return;

    if (DEMO) { nota(msg, 'Pivô precisa da API. Suba o servidor e recarregue.', 'warn'); return; }

    nota(msg, 'Consultando fontes abertas…', '');
    $('resPivo').innerHTML = '<div class="p-empty">lendo fontes…</div>';

    try {
      var d = await A.http('/api/pivo', { method: 'POST', body: { tipo: tipo, valor: valor } });
      $('msgPivo').classList.add('p-hidden');
      renderPivo(d);
    } catch (e) {
      nota(msg, e.message, 'warn');
      $('resPivo').innerHTML = '';
    }
  }

  /* ---------- imagem ---------- */
  function renderImagem(d) {
    var exif = d.exif || {};
    var campos = Object.keys(exif).map(function (k) {
      return '<dt>' + esc(k) + '</dt><dd>' + esc(exif[k]) + '</dd>';
    }).join('');

    var buscas = (d.buscas || []).map(function (b) {
      return '<a class="p-btn p-btn--ghost" href="' + esc(b.url) + '" target="_blank" rel="noopener" ' +
        'style="margin:0 6px 6px 0">' + esc(b.motor) + '</a>';
    }).join('');

    var gps = d.gps
      ? '<div class="p-note p-note--ok" style="margin:12px 0">GPS ' + d.gps.lat + ', ' + d.gps.lon +
        ' · <a href="' + esc(d.gps.mapa) + '" target="_blank" rel="noopener" style="text-decoration:underline">abrir no mapa</a></div>'
      : '';

    $('resImagem').innerHTML =
      '<dl class="p-kv">' +
      '<dt>formato</dt><dd>' + esc(d.formato) + ' · ' +
      (d.dimensoes ? d.dimensoes.largura + '×' + d.dimensoes.altura : '—') + '</dd>' +
      '<dt>bytes</dt><dd>' + esc(d.bytes) + '</dd>' +
      '<dt>origem</dt><dd>' + esc(d.origem) + '</dd>' +
      '<dt>sha-256</dt><dd class="mono" style="font-size:10px;word-break:break-all">' + esc(d.hash_sha256) + '</dd>' +
      (campos || '<dt>exif</dt><dd>—</dd>') +
      '</dl>' + gps +
      (d.aviso ? '<div class="p-note" style="margin:12px 0">' + esc(d.aviso) + '</div>' : '') +
      (buscas ? '<div style="margin-top:14px">' + buscas + '</div>' : '');
  }

  async function analisarImagem(ev) {
    ev.preventDefault();
    var msg = $('msgImagem');
    var arquivo = $('imgArquivo').files[0];
    var url = $('imgUrl').value.trim();

    if (DEMO) { nota(msg, 'Análise de imagem precisa da API.', 'warn'); return; }
    if (!arquivo && !url) { nota(msg, 'Informe uma URL ou escolha um arquivo.', 'warn'); return; }

    var dados = new FormData();
    if (arquivo) dados.append('arquivo', arquivo);
    else dados.append('url', url);

    nota(msg, 'Analisando…', '');
    $('resImagem').innerHTML = '<div class="p-empty">lendo metadados…</div>';

    try {
      var r = await fetch((A.apiBase() || '') + '/api/imagem', {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + A.token() },
        body: dados
      });
      var d = await r.json();
      if (!r.ok) throw new Error(d.detail || 'Falha na análise.');
      $('msgImagem').classList.add('p-hidden');
      renderImagem(d);
    } catch (e) {
      nota(msg, e.message, 'warn');
      $('resImagem').innerHTML = '<div class="p-empty">sem resultado.</div>';
    }
  }

  /* ---------- navegação ---------- */
  var titulos = {
    alvos: 'Alvos monitorados',
    eventos: 'Fluxo de eventos',
    laudos: 'Laudos',
    pivo: 'Pivô de identidade',
    imagem: 'Análise de imagem',
    config: 'Configuração'
  };

  document.querySelectorAll('.p-nav a').forEach(function (a) {
    a.addEventListener('click', function () {
      document.querySelectorAll('.p-nav a').forEach(function (x) { x.classList.remove('on'); });
      a.classList.add('on');
      ['alvos', 'eventos', 'laudos', 'pivo', 'imagem', 'config'].forEach(function (v) {
        $('view-' + v).classList.toggle('p-hidden', v !== a.dataset.view);
      });
      $('viewTitle').textContent = titulos[a.dataset.view];
    });
  });

  /* ---------- boot ---------- */
  var u = S.usuario || {};
  $('userName').textContent = u.nome || 'Cliente';
  if (u.avatar) $('userAvatar').src = u.avatar;
  $('cfgApi').value = A.apiBase();

  fetch((A.apiBase() || '') + '/api/health')
    .then(function (r) { return r.json(); })
    .then(function (h) {
      if (h && h.limite_alvos) $('stLimite').textContent = h.limite_alvos;
    })
    .catch(function () { });

  $('formAlvo').addEventListener('submit', adicionarAlvo);
  $('formLaudo').addEventListener('submit', emitirLaudo);
  $('formPivo').addEventListener('submit', consultarPivo);
  $('formImagem').addEventListener('submit', analisarImagem);
  $('btnAtualizar').addEventListener('click', carregar);
  $('btnSalvarApi').addEventListener('click', testarApi);
  $('btnTesteTelegram').addEventListener('click', testarTelegram);
  $('btnLimparLog').addEventListener('click', function () {
    estado.eventos = [];
    renderEventos();
  });

  carregar();
  if (!DEMO) {
    timer = setInterval(function () {
      if (!estado.online) return;
      A.http('/api/eventos?limit=200').then(function (lista) {
        estado.eventos = lista || [];
        renderEventos();
      }).catch(function () { });
    }, 12000);
  }
})();
