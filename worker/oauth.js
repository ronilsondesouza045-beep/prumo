/**
 * PRUMO — OAuth GitHub no Cloudflare Worker.
 *
 * Três rotas:
 *   GET /auth/github/start      → manda para o GitHub
 *   GET /auth/github/callback   → troca o code pelo token e devolve no fragmento
 *   GET /auth/me                → valida o token e devolve o perfil
 *
 * Deploy:
 *   npm i -g wrangler
 *   wrangler secret put GITHUB_CLIENT_ID
 *   wrangler secret put GITHUB_CLIENT_SECRET
 *   wrangler secret put ORIGEM_PERMITIDA     # https://seu-site.github.io
 *   wrangler deploy
 */

const CABECALHOS_CORS = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'Authorization, Content-Type',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Cache-Control': 'no-store'
};

function json(corpo, status = 200) {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { 'Content-Type': 'application/json', ...CABECALHOS_CORS }
  });
}

function destinoSeguro(pedido, env) {
  const permitido = (env.ORIGEM_PERMITIDA || '').replace(/\/+$/, '');
  try {
    const url = new URL(pedido);
    if (permitido && url.origin === new URL(permitido).origin) return url.toString();
    if (!permitido && /^https?:$/.test(url.protocol)) return url.toString();
  } catch {
    /* cai no fallback */
  }
  return permitido || '';
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === 'OPTIONS') {
      return new Response(null, { headers: CABECALHOS_CORS });
    }

    if (url.pathname === '/auth/github/start') {
      if (!env.GITHUB_CLIENT_ID) return json({ erro: 'GITHUB_CLIENT_ID ausente' }, 500);

      const estado = btoa(
        JSON.stringify({
          d: url.searchParams.get('redirect') || '',
          n: crypto.randomUUID()
        })
      );

      const autorizacao = new URL('https://github.com/login/oauth/authorize');
      autorizacao.searchParams.set('client_id', env.GITHUB_CLIENT_ID);
      autorizacao.searchParams.set('redirect_uri', `${url.origin}/auth/github/callback`);
      autorizacao.searchParams.set('scope', 'read:user');
      autorizacao.searchParams.set('state', estado);

      return Response.redirect(autorizacao.toString(), 302);
    }

    if (url.pathname === '/auth/github/callback') {
      const code = url.searchParams.get('code');
      const bruto = url.searchParams.get('state') || '';
      if (!code) return json({ erro: 'code ausente' }, 400);

      let alvo = '';
      try {
        alvo = destinoSeguro(JSON.parse(atob(bruto)).d, env);
      } catch {
        alvo = destinoSeguro('', env);
      }

      const troca = await fetch('https://github.com/login/oauth/access_token', {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: env.GITHUB_CLIENT_ID,
          client_secret: env.GITHUB_CLIENT_SECRET,
          code
        })
      });

      const dados = await troca.json();
      if (!dados.access_token) {
        return json({ erro: dados.error_description || 'falha na troca do código' }, 400);
      }

      const separador = alvo.includes('#') ? '&' : '#';
      return Response.redirect(
        `${alvo}${separador}gh_token=${encodeURIComponent(dados.access_token)}`,
        302
      );
    }

    if (url.pathname === '/auth/me') {
      const cabecalho = request.headers.get('Authorization') || '';
      const token = cabecalho.replace(/^Bearer\s+/i, '').trim();
      if (!token) return json({ erro: 'token ausente' }, 401);

      const perfil = await fetch('https://api.github.com/user', {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'application/vnd.github+json',
          'User-Agent': 'prumo-auth'
        }
      });

      if (!perfil.ok) return json({ erro: 'token inválido' }, 401);

      const dados = await perfil.json();
      return json({
        login: dados.login,
        nome: dados.name,
        avatar_url: dados.avatar_url,
        perfil: dados.html_url
      });
    }

    if (url.pathname === '/health') {
      return json({ status: 'ok', worker: 'prumo-auth' });
    }

    return json({ erro: 'rota inexistente' }, 404);
  }
};
