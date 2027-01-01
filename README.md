# Monitor de rede

[![Testes](https://github.com/Parreira87/monitor-rede/actions/workflows/testes.yml/badge.svg)](https://github.com/Parreira87/monitor-rede/actions/workflows/testes.yml)

Verifica servidores, portas, sites e certificados, guarda o histórico e avisa quando algo muda.

*Dependency-free network monitor: ping, TCP, HTTP and TLS expiry checks with history and webhook alerts.*

![Print do projeto](docs/print.png)

## Que problema resolve

Em redes pequenas, a queda de um serviço costuma ser descoberta por reclamação, e o certificado de um site só é lembrado depois de vencer. Ferramentas completas de monitoramento exigem servidor, banco e manutenção. Este programa faz o essencial com Python e um arquivo de configuração.

## Teste em um minuto

Precisa de Python 3.10 ou mais novo e do Git.

```bash
pip install git+https://github.com/Parreira87/monitor-rede
git clone https://github.com/Parreira87/monitor-rede
cd monitor-rede/exemplos
monitor-rede verificar alvos.json --html situacao.html
```

O exemplo inclui um serviço parado de propósito, para mostrar como uma falha aparece.

## Uso

| Comando | O que faz |
|---|---|
| `monitor-rede verificar alvos.json` | Faz uma rodada e termina |
| `monitor-rede verificar alvos.json --intervalo 60` | Repete a cada 60 segundos |
| `monitor-rede verificar alvos.json --json` | Imprime o resultado para outro programa ler |
| `monitor-rede disponibilidade --dias 30` | Mostra o percentual de disponibilidade |
| `monitor-rede limpar --dias 90` | Apaga o histórico com mais de 90 dias |

O código de saída é `0` sem falhas, `1` com alguma falha e `2` em erro de configuração, o que facilita o uso no `cron` e no Agendador de Tarefas.

### Alvos

| Tipo | Verifica | Campos próprios |
|---|---|---|
| `ping` | Resposta da máquina | |
| `tcp` | Porta aberta | `porta` |
| `http` | Código de resposta | `status_esperado` (200) |
| `tls` | Validade do certificado | `porta` (443), `dias_aviso` (21) |

Todos aceitam `timeout` em segundos (3), `tentativas` (2) e `limite_ms` (500). `tls` e `http` aceitam `arquivo_ca`, para certificados internos.

### Alertas

Defina a variável de ambiente `MONITOR_REDE_WEBHOOK` com o endereço de um webhook do Slack ou do Discord.

## Decisões técnicas

- **Alerta só na mudança de estado.** Um serviço parado por horas gera um aviso na queda e outro na volta.
- **Repetição antes da falha.** Uma única perda de pacote não vira alarme.
- **O texto do ping é interpretado, não só o código de saída.** No Windows, o ping pode terminar com sucesso mesmo quando o host está inacessível.
- **O webhook é tratado como segredo.** Ele vem do ambiente e nunca aparece em mensagens de erro.
- **Endereços são validados.** Um valor como `-f` não chega ao comando `ping` como opção.

## Limites

O tempo de consulta ao DNS segue a configuração do sistema e pode passar do `timeout`. O alerta que falha não é reenviado.

## Desenvolvimento

```bash
pip install -e ".[dev]"
ruff check . && mypy && pytest
```

## Licença

[MIT](LICENSE). Pode usar, alterar e distribuir, inclusive em projetos comerciais.
