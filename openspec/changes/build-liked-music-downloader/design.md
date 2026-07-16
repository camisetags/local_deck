## Context

O projeto começa vazio e será usado por uma única pessoa em um único Mac. A aplicação precisa acessar uma biblioteca privada do YouTube Music pela sessão existente do Chrome, apresentar uma interface local e produzir MP3s em uma pasta escolhida, sem armazenar credenciais nem expor um serviço na rede local.

Existe risco de mudanças frequentes no acesso ao YouTube. A integração deve ficar isolada atrás de uma interface própria, enquanto seleção, histórico, fila e interface permanecem independentes do `yt-dlp`. Todo o código seguirá a regra do projeto de limitar funções e métodos a no máximo 5–7 linhas.

## Goals / Non-Goals

**Goals:**

- Oferecer seleção manual por padrão e sincronização incremental explicitamente acionada.
- Gerar MP3 CBR 320 kbps com os melhores metadados e capa disponíveis.
- Manter histórico independente por pasta e nunca apagar músicas automaticamente.
- Exibir progresso, permitir cancelamento e recuperar falhas individuais.
- Manter credenciais fora do projeto e limitar escrita à pasta escolhida.

**Non-Goals:**

- Hospedar a aplicação para acesso remoto ou para vários usuários.
- Suportar navegadores além do Chrome ou sistemas além do macOS nesta versão.
- Contornar DRM, paywalls ou restrições de conteúdo.
- Editar curtidas ou playlists no YouTube Music.
- Prometer qualidade real superior à fonte por causa da transcodificação em 320 kbps.

## Decisions

### Backend local em Python

Será usado Python com FastAPI e Uvicorn, escutando exclusivamente em `127.0.0.1`. Essa combinação separa rotas, serviços e modelos, oferece testes HTTP diretos e permite transmitir eventos de progresso. Flask foi considerado, mas exigiria mais infraestrutura própria para validação e eventos; uma aplicação desktop foi descartada por aumentar instalação e empacotamento sem benefício para uso individual.

### Interface web sem framework de frontend

A interface usará HTML, CSS e JavaScript modular, servidos pelo próprio backend. Ela terá estados explícitos para pré-requisitos, pasta, biblioteca, seleção, confirmação incremental, processamento e resumo. React ou outro build frontend foi descartado porque a página tem um único fluxo e não precisa de uma cadeia Node separada.

### Integração isolada com yt-dlp e FFmpeg

Um adaptador encapsulará listagem, cookies, formatos, metadados e downloads do `yt-dlp`. O FFmpeg converterá o melhor áudio disponível para MP3 CBR 320 kbps e incorporará tags e capa. A fila processará uma faixa por vez para simplificar cancelamento, reduzir bloqueios do provedor e produzir progresso previsível.

### Autenticação efêmera pelo Chrome

O perfil mais recente será tentado primeiro, com seleção de outro perfil detectado em caso de falha. O `yt-dlp` lerá os cookies diretamente do perfil a cada operação; o aplicativo não exportará nem copiará cookies. Falhas de sessão, perfil, token exigido pelo provedor ou indisponibilidade serão classificadas e mostradas com ação recomendada.

### Escolha de pasta controlada pelo backend

O botão da página acionará o seletor nativo do macOS pelo backend. O navegador receberá somente uma identificação da escolha; o caminho autorizado ficará na sessão do servidor. Endpoints de escrita não aceitarão caminhos arbitrários enviados pelo cliente, e a pasta será validada como existente e gravável.

### Histórico por destino

Cada pasta terá um diretório oculto `.ytmusic-downloader` com um arquivo de histórico baseado no ID estável do item. Apenas conclusões bem-sucedidas serão registradas. A sincronização calculará a diferença entre os IDs curtidos atuais e os IDs concluídos, sem inferir exclusões e sem remover MP3s.

### Nomes e colisões

O nome preferencial será `Artista - Título.mp3`, sanitizado para o sistema de arquivos. Um arquivo existente nunca será sobrescrito; quando dois itens resultarem no mesmo nome, o novo arquivo receberá um sufixo curto derivado do ID do item.

### Fila observável e cancelável

O backend manterá uma fila única em memória e publicará atualizações de estado para a página. Cancelar impedirá o início de itens pendentes e solicitará a interrupção segura do item atual. Itens já concluídos e registrados serão preservados; falhas continuarão disponíveis para repetição seletiva.

### Segurança local

Além de escutar somente em loopback, operações mutáveis exigirão um token aleatório da sessão e origem local válida. A aplicação não aceitará diretórios fornecidos diretamente por requisições, não registrará cookies e não seguirá links ou nomes de arquivo para fora do destino autorizado.

### Estratégia de testes

Listagem e download serão testados com um adaptador falso. Regras de sincronização, histórico e nomes terão testes unitários; rotas e eventos terão testes de integração; um áudio local pequeno validará bitrate, tags e capa. Um smoke test manual e opcional cobrirá a sessão real do Chrome e uma única faixa autorizada.

## Risks / Trade-offs

- [Mudanças do YouTube ou exigência de token adicional] → Isolar o adaptador, fixar uma versão compatível, permitir atualização e exibir diagnóstico acionável.
- [Sessão ou perfil do Chrome indisponível] → Detectar perfis, permitir troca e orientar novo login sem persistir credenciais.
- [Metadados incompletos] → Usar fallback de título e canal e nunca impedir o download por falta de álbum ou capa.
- [Pouco espaço ou processo interrompido] → Verificar escrita, usar arquivo temporário e só atualizar o histórico após a conclusão.
- [320 kbps não aumenta a qualidade da fonte] → Cumprir o formato solicitado sem afirmar ganho de fidelidade.
- [Biblioteca muito grande] → Carregar progressivamente e manter apenas um download concorrente na primeira versão.

## Migration Plan

Como não há versão anterior, a implantação consiste em instalar dependências, executar os testes e iniciar a aplicação local. A reversão remove o ambiente da aplicação e seus arquivos internos; MP3s e históricos nas pastas escolhidas permanecem intactos e podem ser removidos manualmente.

## Open Questions

Nenhuma decisão funcional permanece aberta para a primeira versão.
