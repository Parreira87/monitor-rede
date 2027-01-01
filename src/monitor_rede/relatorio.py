"""Saídas: terminal, JSON e página HTML."""

from __future__ import annotations

import json
from datetime import datetime
from html import escape

from .historico import Disponibilidade
from .modelos import Estado, Resultado

_ROTULOS = {Estado.OK: "OK", Estado.ATENCAO: "ATENÇÃO", Estado.FALHA: "FALHA"}


def em_texto(resultados: list[Resultado]) -> str:
    largura = max((len(r.alvo.nome) for r in resultados), default=0)
    linhas = [
        f"{_ROTULOS[r.estado]:<8} {r.alvo.nome:<{largura}}  {r.alvo.tipo.value:<4} "
        f"{_latencia(r.latencia_ms):>10}  {r.detalhe}"
        for r in resultados
    ]
    return "\n".join([*linhas, "", resumo(resultados)])


def resumo(resultados: list[Resultado]) -> str:
    total = {estado: sum(r.estado is estado for r in resultados) for estado in Estado}
    return (
        f"{len(resultados)} alvo(s): {total[Estado.OK]} OK, "
        f"{total[Estado.ATENCAO]} em atenção, {total[Estado.FALHA]} em falha"
    )


def em_json(resultados: list[Resultado]) -> str:
    itens = [
        {
            "nome": r.alvo.nome,
            "tipo": r.alvo.tipo.value,
            "destino": r.alvo.destino,
            "estado": r.estado.value,
            "latencia_ms": r.latencia_ms,
            "detalhe": r.detalhe,
            "momento": r.momento.isoformat(timespec="seconds"),
        }
        for r in resultados
    ]
    return json.dumps(itens, ensure_ascii=False, indent=2)


def em_html(resultados: list[Resultado], disponibilidade: list[Disponibilidade]) -> str:
    por_alvo = {d.alvo: d for d in disponibilidade}
    ordem = {Estado.FALHA: 0, Estado.ATENCAO: 1, Estado.OK: 2}
    linhas = []
    for r in sorted(resultados, key=lambda item: ordem[item.estado]):
        historico = por_alvo.get(r.alvo.nome)
        percentual = f"{historico.percentual:.2f}%".replace(".", ",") if historico else "sem dados"
        linhas.append(
            f'<tr><td><span class="e {r.estado.value.lower()}">{_ROTULOS[r.estado]}</span></td>'
            f"<td><b>{escape(r.alvo.nome)}</b><small>{escape(r.alvo.destino)}</small></td>"
            f"<td>{r.alvo.tipo.value.upper()}</td>"
            f'<td class="n">{_latencia(r.latencia_ms)}</td>'
            f'<td class="n">{percentual}</td><td>{escape(r.detalhe)}</td></tr>'
        )
    momento = max((r.momento for r in resultados), default=datetime.now().astimezone())
    return _PAGINA.format(
        momento=momento.astimezone().strftime("%d/%m/%Y às %H:%M:%S"),
        resumo=escape(resumo(resultados)),
        linhas="\n".join(linhas),
    )


def _latencia(valor: float | None) -> str:
    return "-" if valor is None else f"{valor:.1f} ms".replace(".", ",")


_PAGINA = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Situação da rede</title>
<style>
:root{{color-scheme:light dark;--f:#f4f6f8;--c:#fff;--t:#17212b;--s:#586673;--l:#dde3e8;
--ok:#0b6b3a;--okf:#dff3e7;--at:#7a4b00;--atf:#ffefcc;--fa:#a11d1d;--faf:#fde2e1}}
@media(prefers-color-scheme:dark){{:root{{--f:#11171d;--c:#1a222a;--t:#e8edf1;--s:#9dabb7;
--l:#2c3741;--ok:#7fdca6;--okf:#153524;--at:#ffcf70;--atf:#3d2d0c;--fa:#ff9f9a;--faf:#451d1d}}}}
*{{box-sizing:border-box}}
body{{margin:0;padding:32px 20px;background:var(--f);color:var(--t);
font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1040px;margin:auto}}h1{{margin:0;font-size:28px}}
p{{margin:4px 0 24px;color:var(--s)}}
div{{overflow-x:auto;background:var(--c);border:1px solid var(--l);border-radius:10px}}
table{{width:100%;border-collapse:collapse}}
th,td{{padding:12px 16px;text-align:left;border-bottom:1px solid var(--l)}}
tr:last-child td{{border-bottom:0}}th{{font-size:14px;color:var(--s)}}
small{{display:block;color:var(--s);overflow-wrap:anywhere}}
.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
.e{{display:inline-block;padding:2px 10px;border-radius:6px;font-size:13px;font-weight:700}}
.ok{{color:var(--ok);background:var(--okf)}}.atencao{{color:var(--at);background:var(--atf)}}
.falha{{color:var(--fa);background:var(--faf)}}
</style></head><body><main>
<h1>Situação da rede</h1><p>{resumo}. Verificado em {momento}.</p>
<div><table><thead><tr><th>Estado</th><th>Alvo</th><th>Tipo</th><th class="n">Latência</th>
<th class="n">Disponível (30 dias)</th><th>Detalhe</th></tr></thead><tbody>
{linhas}
</tbody></table></div></main></body></html>
"""
