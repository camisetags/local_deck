# UI recovery report

## Status

Concluído no branch `fix/localdeck-ui-recovery`, a partir de `542e850`, em ambiente
isolado Python 3.11 com instalação editável de `.[dev]`.

## Correções

- O `EventSource` permanece aberto em falhas transitórias para usar a reconexão nativa.
  A fila conserva o gate, apresenta um aviso acessível de reconexão e fecha o stream
  explicitamente ao receber snapshot terminal. O terminal limpa o aviso e atualiza a
  prévia sem duplicar handlers ou o POST de criação.
- Escolher uma pasta antes de carregar o catálogo apenas autoriza e exibe o destino.
  Cancelar o seletor retorna sem erro; os fluxos manual e incremental abortam antes do
  POST quando não há destino ativo.
- O endpoint manual retorna `{"job_id": null}` quando todas as faixas selecionadas já
  constam no histórico, sem criar job. A UI não abre SSE, atualiza prévia/baixadas e
  mostra “As faixas selecionadas já estão baixadas”.
- `status.library_loaded` é atualizado após qualquer load bem-sucedido, inclusive uma
  biblioteca vazia, e dirige a renderização de “Catálogo pronto”. Troca de perfil e
  erros de autenticação limpam o estado. Respostas tardias de um perfil anterior são
  ignoradas para não restaurar um catálogo obsoleto.

## Evidência TDD

- SSE RED: a primeira queda encerrava o stream e deixava o job não terminal preso.
  GREEN: duas conexões SSE, um POST manual, duas prévias (inicial e terminal), gate
  bloqueado durante reconexão e liberado após terminal.
- Destino RED: escolha antecipada gerava `library_not_loaded`; cancelamento durante
  start acessava `null.id`. GREEN: zero prévias antes do catálogo, zero alertas e zero
  POSTs ao cancelar.
- Manual RED: a API criava `job-1` com candidatos vazios e a UI tentava `/events/null`.
  GREEN: `job_id:null`, nenhum start/stream e resumo acionável com badges atualizados.
- Status RED: biblioteca vazia continuava “Aguardando”, erro auth preservava “Catálogo
  pronto” e uma resposta tardia podia desfazer a troca de perfil. GREEN nos três casos.

## Verificações

- `pytest -q`: **208 passed, 1 deselected, 1 warning** em 81,50 s. O teste `real` foi
  excluído pela configuração para não usar conta ou rede reais.
- Testes focados de integração/E2E: 83 testes, com duas regressões de título detectadas;
  o aviso de reconexão foi movido para uma região `role="status"` separada e os 3 testes
  afetados passaram antes da suíte final.
- `ruff check .`: aprovado.
- `ruff format --check` nos arquivos Python modificados: aprovado.
- `openspec validate build-liked-music-downloader --type change --strict`: aprovado.
- `git diff --check`: aprovado.
- Auditoria de funções/métodos Python e JavaScript modificados: no máximo 7 linhas de
  corpo.
- Auditoria de segurança do frontend: nenhum uso novo de HTML dinâmico inseguro,
  persistência web ou endpoint externo; token, origem, destino opaco e gate foram
  preservados.

## Preocupações residuais

- A suíte emite o aviso já existente de depreciação do `starlette.testclient` sobre
  `httpx`; não afeta o resultado, mas merece atualização futura da dependência/harness.
- O smoke test com sessão real permanece opt-in e não foi executado, conforme a
  restrição de não usar rede ou conta real.
