/* PRUMO — configuração do cliente
   Único arquivo que você precisa editar para ligar o site à sua infra. */

window.PRUMO = {
  marca: 'PRUMO',

  /* '' = mesma origem (uvicorn serve o site + API juntos, roda local).
     Em produção, coloque a URL do worker/API: 'https://api.seudominio.com' */
  api: '',

  auth: {
    /* 'local'  -> código de acesso conferido no navegador (funciona no GitHub Pages hoje)
       'github' -> OAuth pelo worker em worker/oauth.js */
    modo: 'local',

    /* URL do Cloudflare Worker, sem barra no fim. Ex.: 'https://prumo-auth.seuusuario.workers.dev' */
    githubWorker: '',

    /* SHA-256 do código de acesso do modo local. Padrão: prumo2026
       Gere outro com: node -e "console.log(require('crypto').createHash('sha256').update('SEU_CODIGO').digest('hex'))" */
    codigoHash: '5756bbb9e76ad72b691c46aad898463017cf8c220404fc2a659550ab285e6f95',

    sessaoHoras: 12
  },

  /* Token da API oficial do Instagram fica no servidor (server/.env).
     O navegador nunca recebe credencial. */
  ig: { modo: 'graph' },

  /* Ligado pelo painel; o bot real roda no servidor. */
  telegram: { ativo: true },

  versao: '1.0.0'
};
