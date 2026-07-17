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

O runtime será isolado em `.venv`, criado com o módulo padrão `venv` do Python 3.11 já instalado neste Mac. Instalação, testes e inicialização usarão executáveis dentro de `.venv`; nenhuma dependência será adicionada ao Python global.

### Interface web sem framework de frontend

A interface usará HTML, CSS e JavaScript modular, servidos pelo próprio backend. Ela terá estados explícitos para pré-requisitos, pasta, biblioteca, seleção, confirmação incremental, processamento e resumo. React ou outro build frontend foi descartado porque a página tem um único fluxo e não precisa de uma cadeia Node para build.

### Identidade visual LocalDeck

A direção visual será “Transfer Deck”: uma ferramenta de biblioteca pessoal inspirada em equipamentos contemporâneos de transferência musical, sem imitar uma marca ou aparelho específico. O layout aprovado é catálogo-primeiro: a biblioteca ocupa a área principal e uma lateral funcional conecta fonte, destino, contagem e ações. O risco estético fica concentrado em um único gesto, o playhead laranja atravessando a régua entre fonte e destino durante o processamento; o restante da interface é quieto, preciso e orientado à leitura.

Os tokens de cor são `case-silver #E9EDF5`, `deck-white #F9FBFF`, `transfer-blue #284EF5`, `signal-orange #FF693D`, `ink-navy #0B1535` e `complete-mint #A8FFDC`. Cores de estado manterão contraste textual e nunca serão o único meio de comunicar significado.

Bricolage Grotesque será usada com moderação em títulos, Instrument Sans em textos e controles, e IBM Plex Mono em duração, bitrate, contagens e estados. As fontes serão distribuídas localmente com a aplicação para que a interface não dependa de rede além do acesso funcional ao YouTube Music.

### Layout responsivo e movimento

Em telas amplas, o Transfer Deck permanece como lateral vertical e a fila ativa aparece fixa na base do catálogo. Em telas estreitas, a lateral vira uma régua horizontal compacta, a tabela vira lista e a ação principal fica acessível sem ocultar título, artista ou estado. O layout não criará rolagem horizontal para o fluxo principal.

Somente playhead e progresso terão animação contínua. A preferência `prefers-reduced-motion` removerá transições e atualizará os mesmos estados de forma imediata. Foco visível, ordem de tabulação, alvos confortáveis e contraste serão verificados como parte dos testes de interface.

### Linguagem da interface

A cópia será em português, direta e consistente com as ações aprovadas: “Baixar selecionadas”, “Sincronizar novas”, “Cancelar” e “Repetir falhas”. Estados vazios e erros explicarão o que aconteceu e qual ação resolve o problema, sem jargão como cookies, endpoints ou post-processadores na interface principal.

### Integração isolada com yt-dlp e FFmpeg

Um adaptador encapsulará listagem, cookies, formatos, metadados e downloads do `yt-dlp`. O FFmpeg converterá o melhor áudio disponível para MP3 CBR 320 kbps e incorporará tags e capa. A fila processará uma faixa por vez para simplificar cancelamento, reduzir bloqueios do provedor e produzir progresso previsível.

O adaptador habilitará Node.js 22+ como runtime do resolvedor de desafios JavaScript do `yt-dlp`. A verificação de pré-requisitos bloqueará downloads e exibirá uma correção acionável quando esse runtime estiver ausente ou desatualizado; ele não participa do build da interface.

### Autenticação efêmera pelo Chrome

O perfil mais recente será tentado primeiro, com seleção de outro perfil detectado em caso de falha. O `yt-dlp` lerá os cookies diretamente do perfil a cada operação; o aplicativo não exportará nem copiará cookies. Falhas de sessão, perfil, token exigido pelo provedor ou indisponibilidade serão classificadas e mostradas com ação recomendada.

### Escolha de pasta controlada pelo backend

O botão da página acionará o seletor nativo do macOS pelo backend. O navegador receberá somente uma identificação da escolha; o caminho autorizado ficará na sessão do servidor. Endpoints de escrita não aceitarão caminhos arbitrários enviados pelo cliente, e a pasta será validada como existente e gravável.

### Histórico por destino

Cada pasta terá um diretório oculto `.localdeck` com um arquivo de histórico baseado no ID estável do item. Apenas conclusões bem-sucedidas serão registradas. A sincronização calculará a diferença entre os IDs curtidos atuais e os IDs concluídos, sem inferir exclusões e sem remover MP3s.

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
- [Fontes ou identidade visual aumentarem o peso da página] → Distribuir apenas pesos usados, compactar ativos e manter fallback de sistema legível.

## Migration Plan

Como não há versão anterior, a implantação consiste em instalar dependências, executar os testes e iniciar a aplicação local. A reversão remove o ambiente da aplicação e seus arquivos internos; MP3s e históricos nas pastas escolhidas permanecem intactos e podem ser removidos manualmente.

## Open Questions

Nenhuma decisão funcional permanece aberta para a primeira versão.
