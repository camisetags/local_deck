# LocalDeck

O LocalDeck leva as músicas que você curtiu no YouTube Music para uma pasta do seu Mac.
Você escolhe as faixas, e o aplicativo cria arquivos MP3 organizados para uso pessoal.

## Antes de começar

Você precisa de um Mac com Google Chrome, Python 3.11 a 3.14, Node.js 22 ou mais recente
e Homebrew. Abra o YouTube Music no Chrome e confirme que sua conta está conectada.

Na pasta do LocalDeck, abra o Terminal e execute estas linhas na ordem:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
brew install node
brew install ffmpeg
./start.command
```

Esses comandos mantêm as ferramentas Python dentro da pasta `.venv`. O LocalDeck não
instala pacotes no Python geral do Mac. Nas próximas vezes, basta usar `./start.command`.
Você também pode dar dois cliques em `start.command` no Finder.

## Baixar músicas escolhidas

1. Escolha a pasta que receberá os MP3s.
2. Confira o perfil recente selecionado, escolha outro se necessário e use **Carregar minhas curtidas**.
3. Marque somente as músicas desejadas.
4. Use **Baixar selecionadas** e acompanhe o andamento.

Um arquivo existente nunca é apagado ou substituído. Quando duas músicas resultam no
mesmo nome, o LocalDeck cria um nome diferente para preservar as duas.

## Sincronizar somente as novas

Volte à mesma pasta, carregue suas curtidas e use **Sincronizar novas**. Confira a lista
e confirme antes de começar. O LocalDeck adiciona somente músicas que ainda não foram
concluídas nessa pasta; ele não apaga arquivos nem tenta reproduzir remoções feitas no
YouTube Music.

Cada pasta escolhida guarda seu próprio histórico em `.localdeck/`. Mantenha essa pasta
oculta junto dos MP3s para que a sincronização continue reconhecendo o que já terminou.

## Qualidade, informações e capa

O LocalDeck cria MP3 em 320 kbps e inclui título, artista, álbum e capa quando a fonte
oferece esses dados. Converter para 320 kbps não aumenta a fidelidade do áudio original;
esse número define o formato de saída, não recupera detalhes que não existiam na fonte.

## Privacidade

O aplicativo funciona somente neste Mac, pelo endereço local `127.0.0.1`. Ele não fica
disponível para outros aparelhos da rede. O LocalDeck pede ao Chrome acesso à sessão já
aberta quando precisa consultar o YouTube Music; cookies, senhas e tokens não são
copiados para o projeto.

Os MP3s e o histórico ficam apenas na pasta que você escolheu. O acesso ao YouTube Music
usa a internet normalmente durante a consulta e os downloads.

## Se algo não funcionar

### O Chrome não abre sozinho

Confirme que o Google Chrome está na pasta Aplicativos. Enquanto o LocalDeck estiver
rodando, copie para o Chrome o endereço `http://127.0.0.1:...` mostrado no Terminal. A
porta pode variar quando a preferida já estiver em uso.

### O FFmpeg está ausente

Execute `brew install ffmpeg` e inicie novamente. Se o Homebrew disser que ele já está
instalado, execute `brew upgrade ffmpeg` e tente outra vez.

### O Node.js está ausente ou desatualizado

Execute `brew install node` e confirme que `node --version` mostra a versão 22 ou mais
recente. Se o Homebrew já o instalou, execute `brew upgrade node` e inicie novamente.

### A sessão expirou ou as curtidas não aparecem

Abra `music.youtube.com` no Chrome, entre novamente na conta correta e confirme que as
curtidas aparecem ali. Depois volte ao LocalDeck e carregue a biblioteca outra vez. Se
houver mais de um perfil do Chrome, escolha o perfil que está conectado.

### Há erro de rede

Abra o YouTube Music no Chrome para conferir a conexão. Desative temporariamente VPN ou
filtro de rede que esteja impedindo o acesso, aguarde alguns minutos e tente novamente.

### Falta espaço ou a pasta não aceita arquivos

Libere espaço no Mac ou escolha outra pasta. Confirme também que a pasta não está em uma
unidade desconectada e que você consegue criar um arquivo nela.

### A pasta `.venv` não existe

Volte à seção **Antes de começar** e execute novamente as três primeiras linhas. O
`start.command` para com uma explicação quando esse ambiente não está disponível; ele
nunca tenta instalar dependências globalmente.

## Como encerrar

Volte à janela do Terminal que iniciou o LocalDeck e pressione `Control + C`. Fechar
somente a aba do Chrome não encerra o aplicativo. Se você iniciou com dois cliques,
encerre o processo com `Control + C` antes de fechar a janela do Terminal.
