## Why

O usuário precisa salvar localmente, em MP3, músicas marcadas como gostei no YouTube Music sem selecionar e converter cada item manualmente. Uma aplicação web executada somente neste Mac deve reunir seleção, sincronização incremental, conversão e organização em um fluxo simples.

## What Changes

- Adicionar uma página local que apresenta a biblioteca de músicas curtidas e permite selecionar faixas.
- Aplicar a identidade LocalDeck com catálogo em primeiro plano e um Transfer Deck funcional para fonte, destino e ações.
- Reutilizar a sessão autenticada do Chrome para consultar a biblioteca privada.
- Oferecer download manual por padrão e sincronização incremental somente quando explicitamente escolhida.
- Permitir a escolha de uma pasta local e manter nela o histórico dos itens já baixados.
- Converter o melhor áudio disponível para MP3 CBR 320 kbps.
- Incorporar título, artista, álbum e capa quando esses dados estiverem disponíveis.
- Exibir progresso por faixa, falhas recuperáveis e um resumo ao concluir.

## Capabilities

### New Capabilities

- `local-web-interface`: inicialização e acesso à página local, identidade visual, responsividade, acessibilidade e controles do fluxo.
- `liked-music-access`: autenticação pela sessão do Chrome e listagem de “Músicas que gostei”.
- `download-selection-sync`: seleção manual e sincronização incremental explicitamente acionada.
- `mp3-processing`: obtenção do áudio, conversão para MP3 320 kbps e incorporação de metadados e capa.
- `destination-history`: escolha da pasta de destino, nomes seguros e controle de duplicados por pasta.
- `job-feedback`: fila, progresso, tratamento de falhas e resumo final do processamento.

### Modified Capabilities

Nenhuma. O projeto ainda não possui capacidades existentes.

## Impact

- Novo backend e nova interface web, disponíveis apenas no endereço local do Mac.
- Dependências principais: Python, yt-dlp, FFmpeg e integração com o seletor de pasta do macOS.
- Leitura local da sessão do Chrome e acesso de rede ao YouTube Music durante consultas e downloads.
- Escrita limitada à pasta escolhida pelo usuário e aos dados internos da aplicação.
- Uso destinado exclusivamente a conteúdo que o usuário tenha autorização para baixar.
