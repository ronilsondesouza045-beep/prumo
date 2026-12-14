"""PRUMO — gerador de laudo.

Produz um HTML autocontido, pronto para imprimir em PDF pelo navegador.
Toda evidência entra com hash, fonte e hora UTC.
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from string import Template

MODELO = Template(
    """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>$titulo — $alvo</title>
<style>
  @page { size: A4; margin: 22mm 18mm; }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: #f4f1e8; color: #14140f;
    font-family: "IBM Plex Sans", -apple-system, "Segoe UI", sans-serif;
    font-size: 11pt; line-height: 1.55;
  }
  .folha { max-width: 180mm; margin: 0 auto; padding: 18mm 0 24mm; }
  header { display: flex; justify-content: space-between; align-items: flex-start;
           border-bottom: 1.5px solid #14140f; padding-bottom: 10px; margin-bottom: 26px; }
  .marca { font-family: "IBM Plex Mono", monospace; font-size: 10pt; letter-spacing: .34em; }
  .marca small { display: block; font-size: 6.5pt; letter-spacing: .18em; color: #6b675c; margin-top: 3px; }
  .doc-num { font-family: "IBM Plex Mono", monospace; font-size: 8pt; text-align: right; color: #6b675c; line-height: 1.8; }
  h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 400; font-size: 24pt;
       letter-spacing: -.02em; margin: 0 0 6px; }
  .sub { font-family: "IBM Plex Mono", monospace; font-size: 8pt; letter-spacing: .14em;
         text-transform: uppercase; color: #8a3520; }
  .meta { display: grid; grid-template-columns: 34mm 1fr; gap: 4px 12px;
          margin: 22px 0 30px; font-size: 9.5pt; }
  .meta dt { font-family: "IBM Plex Mono", monospace; font-size: 7.5pt; letter-spacing: .1em;
             text-transform: uppercase; color: #6b675c; padding-top: 2px; }
  .meta dd { margin: 0; }
  h2 { font-family: "IBM Plex Mono", monospace; font-size: 8pt; letter-spacing: .16em;
       text-transform: uppercase; color: #14140f; border-bottom: 1px solid #14140f;
       padding-bottom: 6px; margin: 34px 0 14px; font-weight: 500; }
  table { width: 100%; border-collapse: collapse; font-size: 8.5pt; }
  th { text-align: left; font-family: "IBM Plex Mono", monospace; font-size: 7pt;
       letter-spacing: .1em; text-transform: uppercase; color: #6b675c;
       padding: 6px 8px; border-bottom: 1px solid #a8a392; font-weight: 500; }
  td { padding: 7px 8px; border-bottom: 1px solid #ddd7c6; vertical-align: top; }
  td.mono { font-family: "IBM Plex Mono", monospace; font-size: 7.5pt; color: #4a4740; white-space: nowrap; }
  .hash { font-family: "IBM Plex Mono", monospace; font-size: 6.5pt; color: #8a3520; word-break: break-all; }
  .nota { font-size: 8.5pt; color: #4a4740; border-left: 2px solid #8a3520;
          padding: 8px 12px; background: #ece7d8; margin: 18px 0; }
  .limites li { font-size: 9pt; margin-bottom: 6px; }
  .assinatura { margin-top: 46px; padding-top: 14px; border-top: 1px solid #14140f;
                display: flex; justify-content: space-between; font-size: 8pt; color: #6b675c; }
  .vazio { padding: 16px; text-align: center; color: #8a857a; font-size: 9pt; }
  footer { margin-top: 28px; font-family: "IBM Plex Mono", monospace;
           font-size: 6.5pt; letter-spacing: .08em; color: #8a857a; text-transform: uppercase; }
  @media print { body { background: #fff; } .folha { padding-top: 0; } }
</style>
</head>
<body>
<div class="folha">

  <header>
    <div class="marca">PRUMO<small>INTELIGÊNCIA DE FONTES ABERTAS</small></div>
    <div class="doc-num">
      DOC · $numero<br>
      EMITIDO · $emissao<br>
      PÁGINAS · 1 de 1
    </div>
  </header>

  <span class="sub">Laudo técnico de fontes abertas</span>
  <h1>$titulo</h1>

  <dl class="meta">
    <dt>Alvo</dt><dd>$alvo</dd>
    <dt>Tipo</dt><dd>$tipo</dd>
    <dt>Rótulo do caso</dt><dd>$rotulo</dd>
    <dt>Período coberto</dt><dd>$periodo</dd>
    <dt>Evidências</dt><dd>$total evidências registradas com hash SHA-256</dd>
    <dt>Emitido por</dt><dd>$emissor</dd>
  </dl>

  <h2>1. Objeto</h2>
  <p>Este documento reúne o resultado da coleta em fontes abertas sobre o alvo identificado
  acima, no período declarado. Cada evidência foi registrada com conteúdo canônico, hora em
  UTC e hash SHA-256 calculado no instante da captura.</p>

  <h2>2. Evidências</h2>
  $tabela

  <h2>3. Limites técnicos declarados</h2>
  <ul class="limites">
    <li>Não houve interceptação de comunicação, acesso a conta de terceiro ou instalação de
        software em equipamento alheio.</li>
    <li>Presença em WhatsApp depende da configuração de privacidade do alvo. Ausência de
        evento é registrada como ausência de sinal, não como inatividade.</li>
    <li>Perfil privado no Instagram não expõe conteúdo pela API oficial. O que não é público
        não aparece neste laudo.</li>
    <li>Metadados de imagem só existem quando o arquivo original os preserva.</li>
    <li>Homônimo é risco inerente. Cada vínculo traz o grau de confiança da fonte.</li>
  </ul>

  <div class="nota">
    Documento de parte. Não substitui perícia oficial nem laudo de instituto criminal.
    A integridade de cada linha pode ser verificada recalculando o SHA-256 do conteúdo
    canônico informado na coluna de hash.
  </div>

  <h2>4. Declaração</h2>
  <p>As informações foram obtidas exclusivamente de fontes abertas e de APIs oficiais,
  no escopo contratado, com registro de integridade. Este laudo descreve o que a fonte
  permite afirmar — não opinião, não inferência sem lastro.</p>

  <div class="assinatura">
    <span>$emissor · responsável técnico</span>
    <span>$cidade, $emissao</span>
  </div>

  <footer>
    PRUMO Inteligência de Fontes Abertas · CNPJ 00.000.000/0001-00 ·
    documento gerado automaticamente, válido sem assinatura manual
  </footer>
</div>
</body>
</html>
"""
)


def _resumir(payload: dict) -> str:
    if not payload:
        return "—"
    partes = []
    for chave, valor in payload.items():
        if isinstance(valor, (dict, list)):
            valor = json.dumps(valor, ensure_ascii=False)
        texto = str(valor)
        if len(texto) > 140:
            texto = texto[:137] + "…"
        partes.append(f"{chave}: {texto}")
        if len(partes) >= 4:
            break
    return " · ".join(partes)


def _tabela(eventos: list[dict]) -> str:
    if not eventos:
        return '<div class="vazio">Nenhuma evidência registrada para este alvo.</div>'

    linhas = []
    for ev in eventos:
        criado = ev.get("criado_em", "")
        if criado:
            try:
                criado = datetime.fromisoformat(criado).astimezone(timezone.utc).strftime(
                    "%d/%m/%Y %H:%M:%S UTC"
                )
            except ValueError:
                pass
        linhas.append(
            "<tr>"
            f'<td class="mono">{html.escape(str(criado))}</td>'
            f"<td>{html.escape(str(ev.get('tipo', '')))}</td>"
            f"<td>{html.escape(_resumir(ev.get('payload') or {}))}</td>"
            f'<td class="mono">{html.escape(str(ev.get("fonte", "") or "—"))}</td>'
            f'<td class="hash">{html.escape(str(ev.get("hash", "")))}</td>'
            "</tr>"
        )

    return (
        "<table>"
        "<thead><tr><th>Data / hora</th><th>Tipo</th><th>Conteúdo</th>"
        "<th>Fonte</th><th>SHA-256</th></tr></thead>"
        "<tbody>" + "".join(linhas) + "</tbody></table>"
    )


def gerar(
    *,
    numero: str,
    titulo: str,
    alvo: dict,
    eventos: list[dict],
    emissor: str = "PRUMO",
    cidade: str = "São Paulo",
) -> str:
    emissao = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")

    datas = [e.get("criado_em") for e in eventos if e.get("criado_em")]
    if datas:
        inicio = min(datas)[:10]
        fim = max(datas)[:10]
        periodo = f"{inicio} a {fim}" if inicio != fim else inicio
    else:
        periodo = "sem registro"

    return MODELO.substitute(
        numero=html.escape(numero),
        titulo=html.escape(titulo),
        alvo=html.escape(str(alvo.get("valor", ""))),
        tipo=html.escape(str(alvo.get("tipo", ""))),
        rotulo=html.escape(str(alvo.get("rotulo") or "—")),
        periodo=html.escape(periodo),
        total=len(eventos),
        emissor=html.escape(emissor),
        cidade=html.escape(cidade),
        emissao=html.escape(emissao),
        tabela=_tabela(eventos),
    )
