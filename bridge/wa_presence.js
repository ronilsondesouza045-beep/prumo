#!/usr/bin/env node
/* PRUMO — ponte de presença do WhatsApp.
 *
 * Um número burner pareado observa N alvos. Para cada número da watchlist:
 *   - confirma existência (onWhatsApp)
 *   - assina presença (presenceSubscribe)
 *   - publica evento assinado na API a cada mudança de estado
 *
 * Limite real: se o alvo esconde "visto por último" para todos, não há
 * presença a receber. A ponte reporta ausência — nunca inventa atividade.
 */

import { fileURLToPath } from 'node:url';
import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
  jidNormalizedUser
} from '@whiskeysockets/baileys';
import qrcode from 'qrcode-terminal';
import pino from 'pino';

/* .env opcional ao lado deste arquivo */
try {
  process.loadEnvFile(fileURLToPath(new URL('./.env', import.meta.url)));
} catch {
  /* sem .env: usa variáveis de ambiente ou os padrões abaixo */
}

const API = (process.env.PRUMO_API || 'http://127.0.0.1:8787').replace(/\/+$/, '');
const SEGREDO = process.env.PONTE_SEGREDO || 'ponte-local';
const INTERVALO_ALVOS = Number(process.env.INTERVALO_ALVOS || 60000);
const RESSINCRONIZAR_MS = 8 * 60 * 1000;

const controle = new Map(); // alvoId -> { alvo, jid, estado, foto, assinadoEm }
const porJid = new Map(); // jid -> alvoId

let sock = null;
let conectado = false;

async function api(caminho, opcoes = {}) {
  const resposta = await fetch(API + caminho, {
    ...opcoes,
    headers: {
      'Content-Type': 'application/json',
      'X-Ponte-Segredo': SEGREDO,
      ...(opcoes.headers || {})
    }
  });
  if (!resposta.ok) {
    throw new Error(`${opcoes.method || 'GET'} ${caminho} → ${resposta.status}`);
  }
  return resposta.json();
}

async function registrar(alvoId, tipo, payload) {
  try {
    await api('/api/eventos', {
      method: 'POST',
      body: JSON.stringify({
        alvo_id: alvoId,
        tipo,
        payload,
        fonte: 'bridge/baileys'
      })
    });
    const etiqueta = payload.estado || payload.url || payload.numero || '';
    console.log(`[evento] ${tipo.padEnd(16)} ${etiqueta}`.trimEnd());
  } catch (erro) {
    console.error(`[evento recusado] ${erro.message}`);
  }
}

function jidDoNumero(valor) {
  const digitos = String(valor).replace(/\D/g, '');
  return `${digitos}@s.whatsapp.net`;
}

async function observar(alvo) {
  if (!sock || !conectado) return;

  const jid = jidDoNumero(alvo.valor);
  const registro = controle.get(alvo.id) || {};

  try {
    const [checagem] = (await sock.onWhatsApp(jid)) || [];
    if (!checagem || !checagem.exists) {
      if (registro.estado !== 'sem_conta') {
        controle.set(alvo.id, { ...registro, alvo, jid, estado: 'sem_conta' });
        await registrar(alvo.id, 'numero_sem_conta', { numero: alvo.valor });
      }
      return;
    }

    registro.alvo = alvo;
    registro.jid = checagem.jid || jid;
    registro.estado = registro.estado === 'sem_conta' ? undefined : registro.estado;
    controle.set(alvo.id, registro);
    porJid.set(jidNormalizedUser(registro.jid), alvo.id);
    porJid.set(registro.jid, alvo.id);

    await sock.presenceSubscribe(registro.jid);
    registro.assinadoEm = Date.now();

    if (!registro.foto) {
      try {
        const url = await sock.profilePictureUrl(registro.jid, 'image');
        if (url) {
          registro.foto = true;
          await registrar(alvo.id, 'foto', { url });
        }
      } catch {
        /* foto restrita: segue sem */
      }
    }

    console.log(`[alvo] ${alvo.valor} → assinado`);
  } catch (erro) {
    console.error(`[alvo ${alvo.valor}] ${erro.message}`);
  }
}

async function sincronizar() {
  if (!conectado) return;

  try {
    const alvos = await api('/api/ponte/alvos');
    for (const alvo of alvos) {
      const registro = controle.get(alvo.id);
      if (!registro || !registro.jid || registro.estado === 'sem_conta') {
        await observar(alvo);
      }
    }
  } catch (erro) {
    console.error(`[watchlist] ${erro.message}`);
  }

  const agora = Date.now();
  for (const registro of controle.values()) {
    if (!registro.jid) continue;
    if (agora - (registro.assinadoEm || 0) > RESSINCRONIZAR_MS) {
      try {
        await sock.presenceSubscribe(registro.jid);
        registro.assinadoEm = agora;
      } catch {
        /* próxima rodada tenta de novo */
      }
    }
  }
}

function tratarPresenca({ id, presences }) {
  if (!presences) return;

  const candidatos = [id, jidNormalizedUser(id), ...Object.keys(presences)];
  let jid = null;
  for (const candidato of candidatos) {
    if (candidato && porJid.has(candidato)) {
      jid = candidato;
      break;
    }
  }
  if (!jid) return;

  const alvoId = porJid.get(jid);
  const registro = controle.get(alvoId);
  if (!registro) return;

  const info = presences[jid] || presences[id] || {};
  const estado = info.lastKnownPresence;
  if (!estado || estado === registro.estado) return;

  registro.estado = estado;
  registrar(alvoId, 'presence', {
    estado,
    ultimo_visto: info.lastSeen || null
  });
}

async function iniciar() {
  const pastaAuth = fileURLToPath(new URL('./auth', import.meta.url));
  const { state, saveCreds } = await useMultiFileAuthState(pastaAuth);
  const { version } = await fetchLatestBaileysVersion();

  sock = makeWASocket({
    version,
    auth: state,
    logger: pino({ level: 'silent' }),
    browser: ['PRUMO', 'Chrome', '120.0.0'],
    syncFullHistory: false,
    markOnlineOnConnect: false
  });

  sock.ev.on('creds.update', saveCreds);
  sock.ev.on('presence.update', tratarPresenca);
  sock.ev.on('messages.upsert', () => {
    /* a ponte não lê conteúdo — só presença */
  });

  sock.ev.on('connection.update', (atualizacao) => {
    const { connection, lastDisconnect, qr } = atualizacao;

    if (qr) {
      console.log('\nEscaneie no WhatsApp do número burner:');
      console.log('Aparelhos conectados → Conectar aparelho\n');
      qrcode.generate(qr, { small: true });
    }

    if (connection === 'open') {
      conectado = true;
      console.log(`Conectado. Observando via ${API}\n`);
      sincronizar();
    }

    if (connection === 'close') {
      conectado = false;
      const codigo = lastDisconnect?.error?.output?.statusCode;
      if (codigo === DisconnectReason.loggedOut) {
        console.error('Sessão encerrada no celular. Apague bridge/auth e pareie de novo.');
        process.exit(1);
      }
      console.log('Conexão caiu. Reconectando em 5s…');
      setTimeout(iniciar, 5000);
    }
  });
}

/* sinal de vida para o /api/health não confundir silêncio com queda */
setInterval(() => {
  if (conectado) api('/api/ponte/ping', { method: 'POST' }).catch(() => {});
}, 60000);

setInterval(sincronizar, INTERVALO_ALVOS);

process.on('SIGINT', () => {
  console.log('\nEncerrando ponte.');
  process.exit(0);
});

iniciar().catch((erro) => {
  console.error('Falha ao iniciar:', erro);
  process.exit(1);
});
