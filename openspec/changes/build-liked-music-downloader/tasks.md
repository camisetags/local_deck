# LocalDeck Liked Music Downloader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir uma página local que lê “Músicas que gostei” pela sessão do Chrome e salva seleções ou somente novidades como MP3 320 kbps com metadados e capa.

**Architecture:** Uma aplicação FastAPI em `127.0.0.1` serve a interface LocalDeck e coordena adaptadores pequenos para Chrome, yt-dlp, FFmpeg, pasta, histórico e fila. Dependências externas ficam atrás de interfaces injetáveis para que a suíte padrão use fakes e nunca dependa da conta do usuário ou faça downloads reais.

**Tech Stack:** Python 3.11 em `.venv`, FastAPI 0.139.0, Uvicorn 0.51.0, yt-dlp 2026.7.4, Node.js 22+, FFmpeg/Homebrew, Mutagen 1.48.1, HTML/CSS/JavaScript, pytest 9.1.1, pytest-asyncio 1.4.0, Playwright 1.61.0 e Ruff 0.15.20.

## Global Constraints

- Criar `.venv` com `python3 -m venv .venv`; nunca instalar pacotes no Python global.
- Executar Python, pip, pytest e Ruff pelos binários de `.venv/bin/`.
- Suportar somente macOS Apple Silicon, Python `>=3.11,<3.15`, Node.js `>=22` e Google Chrome nesta versão.
- Escutar exclusivamente em `127.0.0.1`; endpoints mutáveis exigem origem local e token de sessão.
- Nenhuma função ou método pode ultrapassar 7 linhas; preferir 5 linhas quando a leitura não piorar.
- Não persistir senha, cookie ou token do Chrome e não aceitar caminho de destino enviado pelo navegador.
- Download manual é o padrão; sincronização incremental só começa após ação e confirmação explícitas.
- Nunca apagar nem sobrescrever MP3s; registrar histórico apenas após a colocação final bem-sucedida.
- Produzir MP3 CBR 320 kbps com título, artista, álbum e capa quando disponíveis.
- Usar os tokens LocalDeck e fontes locais definidos em `design.md`; não carregar fontes por CDN.
- A suíte padrão não acessa YouTube nem conta real; integração real fica marcada com `@pytest.mark.real`.

---

## File Structure

```text
pyproject.toml                         dependências, ferramentas e entry point
start.command                         inicializador macOS que exige .venv
README.md                             instalação, uso, privacidade e diagnóstico
src/localdeck/models.py               modelos e enums compartilhados
src/localdeck/prerequisites.py        detecção de Chrome, Node.js 22+, FFmpeg e runtime
src/localdeck/chrome.py               descoberta segura de perfis do Chrome
src/localdeck/library.py              porta e adaptador yt-dlp para músicas curtidas
src/localdeck/destination.py          seletor macOS e registro de destinos autorizados
src/localdeck/history.py              histórico atômico por pasta
src/localdeck/filenames.py            nomes seguros e colisões
src/localdeck/selection.py            seleção manual e diferença incremental
src/localdeck/media.py                yt-dlp, FFmpeg, metadados, capa e cancelamento
src/localdeck/jobs.py                 fila serial, estados, repetição e eventos
src/localdeck/security.py             token, origem e proteção de caminhos
src/localdeck/services.py             composição explícita das dependências
src/localdeck/api.py                  rotas HTTP e SSE
src/localdeck/app.py                  fábrica FastAPI e arquivos estáticos
src/localdeck/main.py                 abertura do navegador e Uvicorn loopback
src/localdeck/static/index.html       estrutura semântica LocalDeck
src/localdeck/static/css/*.css        tokens, layout catálogo-primeiro e estados
src/localdeck/static/js/*.js          API, store, renderização e eventos
src/localdeck/static/fonts/*          três famílias aprovadas e licenças OFL
scripts/fetch_fonts.py                baixa ativos tipográficos de fontes oficiais
tests/unit/*                          regras puras e adaptadores falsos
tests/integration/*                   FastAPI, eventos, mídia local e segurança
tests/e2e/*                           fluxos visuais no Chrome com backend falso
tests/real/*                          smoke test manual e opt-in
```

## Task 1: Ambiente isolado e fundação do domínio

**Files:**
- Create: `pyproject.toml`
- Create: `src/localdeck/__init__.py`
- Create: `src/localdeck/models.py`
- Create: `src/localdeck/prerequisites.py`
- Create: `tests/unit/test_prerequisites.py`
- Modify: `.gitignore`

**Interfaces:**
- Produces: `Song`, `ChromeProfile`, `PrerequisiteStatus`, `JobItemState`, `ProgressEvent`.
- Produces: `check_prerequisites(which: Callable[[str], str | None]) -> PrerequisiteStatus`.

- [x] 1.1 Criar o ambiente virtual e confirmar o isolamento

Run:

```bash
python3 -m venv .venv
.venv/bin/python -c "import sys; print(sys.prefix.endswith('.venv'))"
```

Expected: imprime `True`; `which python3` continua apontando para o Python do sistema fora do shell ativado.

- [x] 1.2 Criar `pyproject.toml` com dependências diretas fixadas

```toml
[build-system]
requires = ["setuptools>=80"]
build-backend = "setuptools.build_meta"

[project]
name = "localdeck"
version = "0.1.0"
requires-python = ">=3.11,<3.15"
dependencies = [
  "fastapi==0.139.0",
  "uvicorn==0.51.0",
  "yt-dlp[default]==2026.7.4",
  "mutagen==1.48.1",
]

[project.optional-dependencies]
dev = [
  "httpx==0.28.1",
  "playwright==1.61.0",
  "pytest==9.1.1",
  "pytest-asyncio==1.4.0",
  "ruff==0.15.20",
]

[project.scripts]
localdeck = "localdeck.main:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
localdeck = ["static/**/*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
markers = ["real: requires the real Chrome session and network"]
addopts = "-m 'not real'"

[tool.ruff]
line-length = 100
target-version = "py311"
```

Run: `.venv/bin/python -m pip install --upgrade pip && .venv/bin/python -m pip install -e '.[dev]'`

Expected: instalação termina sem escrever em `$(python3 -m site --user-site)`.

- [x] 1.3 Escrever o teste que falha para os pré-requisitos

```python
from localdeck.prerequisites import check_prerequisites

def test_reports_missing_ffmpeg():
    status = check_prerequisites(lambda name: "/ok" if name != "ffmpeg" else None)
    assert status.ffmpeg is False
    assert status.chrome is True
```

Run: `.venv/bin/python -m pytest tests/unit/test_prerequisites.py -v`

Expected: FAIL com `ModuleNotFoundError: No module named 'localdeck.prerequisites'`.

- [x] 1.4 Implementar modelos imutáveis e verificação mínima

```python
@dataclass(frozen=True, slots=True)
class PrerequisiteStatus:
    python: bool
    chrome: bool
    ffmpeg: bool
    node: bool

def check_prerequisites(which):
    python_ok = sys.version_info[:2] >= (3, 11)
    chrome_ok = CHROME_APP.exists()
    ffmpeg_ok = which("ffmpeg") is not None
    return PrerequisiteStatus(python_ok, chrome_ok, ffmpeg_ok, node_supported(which("node")))
```

Adicionar em `models.py` estes contratos exatos:

```python
@dataclass(frozen=True, slots=True)
class Song:
    id: str
    url: str
    title: str
    artist: str
    album: str | None = None
    thumbnail_url: str | None = None
    duration_seconds: int | None = None

@dataclass(frozen=True, slots=True)
class ChromeProfile:
    key: str
    name: str
    path: Path

@dataclass(frozen=True, slots=True)
class ProgressEvent:
    song_id: str
    phase: str
    percent: float | None

class JobItemState(StrEnum):
    QUEUED = "queued"
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"
    CANCELED = "canceled"
```

- [x] 1.5 Verificar fundação e commitar

Run:

```bash
.venv/bin/python -m pytest tests/unit/test_prerequisites.py -v
.venv/bin/ruff check src tests
```

Expected: testes PASS e Ruff sem erros.

```bash
git add .gitignore pyproject.toml src/localdeck tests/unit/test_prerequisites.py
git commit -m "build: create isolated Python foundation"
```

## Task 2: Destino autorizado, nomes e histórico atômico

**Files:**
- Create: `src/localdeck/destination.py`
- Create: `src/localdeck/filenames.py`
- Create: `src/localdeck/history.py`
- Create: `tests/unit/test_destination.py`
- Create: `tests/unit/test_filenames.py`
- Create: `tests/unit/test_history.py`

**Interfaces:**
- Produces: `DestinationRegistry.choose() -> DestinationView | None`.
- Produces: `DestinationRegistry.resolve(destination_id: str) -> Path`.
- Produces: `safe_mp3_path(root: Path, song: Song) -> Path`.
- Produces: `History.completed() -> set[str]` e `History.record(song_id: str) -> None`.
- Define: `DestinationView(id: str, name: str)`; nenhum campo contém o caminho absoluto.

- [x] 2.1 Escrever testes que rejeitam caminho do cliente e destino sem escrita

```python
def test_registry_resolves_only_authorized_id(tmp_path):
    registry = DestinationRegistry(FakePicker(tmp_path))
    chosen = registry.choose()
    assert registry.resolve(chosen.id) == tmp_path.resolve()
    with pytest.raises(UnknownDestination):
        registry.resolve(str(tmp_path))
```

Run: `.venv/bin/python -m pytest tests/unit/test_destination.py -v`

Expected: FAIL porque `DestinationRegistry` ainda não existe.

- [x] 2.2 Implementar seletor macOS injetável e registro em memória

```python
def macos_picker() -> Path | None:
    script = 'POSIX path of (choose folder with prompt "Escolha a pasta dos MP3s")'
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return Path(result.stdout.strip()) if result.returncode == 0 else None

def choose(self):
    path = self._picker()
    if path is None:
        return None
    return self._authorize(path)
```

`_authorize` resolve o caminho, confirma `is_dir()` e `os.access(path, os.W_OK)`, cria UUID aleatório e retorna somente `DestinationView(id, name)`.

- [x] 2.3 Escrever testes de sanitização, colisão e contenção

```python
def test_collision_gets_stable_id_suffix(tmp_path, song):
    first = tmp_path / "Artista - Título.mp3"
    first.touch()
    result = safe_mp3_path(tmp_path, song)
    assert result.name == f"Artista - Título [{song.id[:8]}].mp3"
```

Run: `.venv/bin/python -m pytest tests/unit/test_filenames.py -v`

Expected: FAIL porque `safe_mp3_path` ainda não existe.

- [x] 2.4 Implementar nomes seguros e histórico com troca atômica

```python
def safe_mp3_path(root, song):
    stem = sanitize(f"{song.artist} - {song.title}")
    preferred = root / f"{stem}.mp3"
    return preferred if not preferred.exists() else root / f"{stem} [{song.id[:8]}].mp3"

def record(self, song_id):
    values = self.completed() | {song_id}
    payload = json.dumps({"version": 1, "completed": sorted(values)})
    self._atomic_write(payload)
```

`sanitize` remove `/`, `:`, NUL e controles, normaliza espaços e impede `.`/`..`; `_atomic_write` grava dentro de `.localdeck/` e usa `os.replace` no mesmo volume.

- [x] 2.5 Rodar testes de armazenamento e commitar

Run: `.venv/bin/python -m pytest tests/unit/test_destination.py tests/unit/test_filenames.py tests/unit/test_history.py -v`

Expected: PASS, incluindo histórico ausente, JSON corrompido, falha antes do replace e colisão.

```bash
git add src/localdeck/destination.py src/localdeck/filenames.py src/localdeck/history.py tests/unit
git commit -m "feat: authorize destinations and track local history"
```

## Task 3: Perfis do Chrome e listagem das músicas curtidas

**Files:**
- Create: `src/localdeck/chrome.py`
- Create: `src/localdeck/library.py`
- Create: `tests/fixtures/chrome_local_state.json`
- Create: `tests/unit/test_chrome.py`
- Create: `tests/unit/test_library.py`

**Interfaces:**
- Produces: `list_profiles(chrome_root: Path) -> tuple[ChromeProfile, ...]`.
- Produces: protocolo `MusicLibrary.fetch(profile: ChromeProfile) -> list[Song]`.
- Produces: `YtDlpLibrary.fetch(profile: ChromeProfile) -> list[Song]`.

- [x] 3.1 Escrever testes para ordem recente e nomes de perfis

```python
def test_profiles_follow_last_active_order(chrome_root):
    profiles = list_profiles(chrome_root)
    assert [item.key for item in profiles] == ["Profile 2", "Default"]
    assert profiles[0].name == "Música"
```

Run: `.venv/bin/python -m pytest tests/unit/test_chrome.py -v`

Expected: FAIL porque `list_profiles` ainda não existe.

- [x] 3.2 Implementar leitura somente de `Local State`

```python
def list_profiles(chrome_root):
    state = json.loads((chrome_root / "Local State").read_text())
    cache = state.get("profile", {}).get("info_cache", {})
    order = state.get("profile", {}).get("last_active_profiles", [])
    return tuple(_profile(key, cache[key], chrome_root) for key in order if key in cache)
```

Não abrir o banco `Cookies`, não copiar arquivos do Chrome e incluir `Default` como fallback quando a lista recente vier vazia.

- [x] 3.3 Escrever teste do adaptador com resposta yt-dlp falsa

```python
def test_library_maps_available_metadata(fake_ydl, profile):
    songs = YtDlpLibrary(fake_ydl).fetch(profile)
    assert songs[0].title == "Midnight City"
    assert songs[0].artist == "M83"
    assert songs[0].album == "Hurry Up, We're Dreaming"
```

Run: `.venv/bin/python -m pytest tests/unit/test_library.py -v`

Expected: FAIL porque `YtDlpLibrary` ainda não existe.

- [x] 3.4 Implementar listagem completa e classificação de erros

```python
def _list_options(profile):
    return {"cookiesfrombrowser": ("chrome", str(profile.path), None, None),
            "extract_flat": True, "quiet": True, "ignoreerrors": True}

def fetch(self, profile):
    with self._factory(_list_options(profile)) as ydl:
        info = ydl.extract_info(LIKED_MUSIC_URL, download=False)
    return [map_song(item) for item in info.get("entries", []) if item]
```

Usar `https://music.youtube.com/playlist?list=LM`; `map_song` aplica fallback `track/title` e `artist/uploader/channel`. Traduzir falhas para `SessionExpired`, `ProviderAuthChanged`, `NetworkUnavailable` ou `LibraryUnavailable` sem expor cookies em logs.

- [x] 3.5 Rodar testes de perfis/listagem e commitar

Run: `.venv/bin/python -m pytest tests/unit/test_chrome.py tests/unit/test_library.py -v`

Expected: PASS, incluindo paginação/entries completas, item nulo e metadados ausentes.

```bash
git add src/localdeck/chrome.py src/localdeck/library.py tests/fixtures tests/unit
git commit -m "feat: load liked music through Chrome session"
```

## Task 4: Seleção manual e sincronização incremental

**Files:**
- Create: `src/localdeck/selection.py`
- Create: `tests/unit/test_selection.py`

**Interfaces:**
- Produces: `manual_candidates(ids: set[str], songs: list[Song], completed: set[str]) -> list[Song]`.
- Produces: `incremental_candidates(songs: list[Song], completed: set[str]) -> list[Song]`.

- [x] 4.1 Escrever cenários que fixam a semântica dos dois modos

```python
def test_manual_uses_only_selected_new_songs(songs):
    result = manual_candidates({"b", "c"}, songs, {"c"})
    assert [song.id for song in result] == ["b"]

def test_incremental_never_returns_unliked_history(songs):
    result = incremental_candidates(songs, {"old", "a"})
    assert [song.id for song in result] == ["b", "c"]
```

Run: `.venv/bin/python -m pytest tests/unit/test_selection.py -v`

Expected: FAIL porque as funções ainda não existem.

- [x] 4.2 Implementar funções puras preservando a ordem da biblioteca

```python
def manual_candidates(ids, songs, completed):
    wanted = ids - completed
    return [song for song in songs if song.id in wanted]

def incremental_candidates(songs, completed):
    return [song for song in songs if song.id not in completed]
```

- [x] 4.3 Verificar casos vazios e commitar

Run: `.venv/bin/python -m pytest tests/unit/test_selection.py -v`

Expected: PASS para seleção vazia, tudo concluído, IDs desconhecidos e ordem estável.

```bash
git add src/localdeck/selection.py tests/unit/test_selection.py
git commit -m "feat: define manual and incremental selection"
```

## Task 5: Conversão MP3, metadados, capa e cancelamento

**Files:**
- Create: `src/localdeck/media.py`
- Create: `tests/unit/test_media_options.py`
- Create: `tests/integration/test_media_local.py`
- Create: `tests/fixtures/tone.wav`
- Create: `tests/fixtures/cover.jpg`

**Interfaces:**
- Produces: `MediaDownloader.download(song, profile, root, on_progress, cancel) -> Path`.
- Consumes: `safe_mp3_path`, `ChromeProfile`, `Song`, callback `Callable[[ProgressEvent], None]` e `threading.Event`.

- [x] 5.1 Escrever teste exato das opções do yt-dlp

```python
def test_download_options_request_mp3_320_with_tags(profile, tmp_path):
    options = build_options(profile, tmp_path, lambda event: None, Event())
    processors = {item["key"]: item for item in options["postprocessors"]}
    assert processors["FFmpegExtractAudio"]["preferredquality"] == "320"
    assert {"FFmpegMetadata", "EmbedThumbnail"} <= processors.keys()
```

Run: `.venv/bin/python -m pytest tests/unit/test_media_options.py -v`

Expected: FAIL porque `build_options` ainda não existe.

- [x] 5.2 Implementar opções, progresso normalizado e cancelamento

```python
def _progress_hook(callback, cancel):
    def hook(data):
        if cancel.is_set():
            raise DownloadCanceled("cancelado pelo usuário")
        callback(normalize_progress(data))
    return hook

def build_options(profile, temp, callback, cancel):
    return {"cookiesfrombrowser": ("chrome", str(profile.path), None, None),
            "format": "bestaudio/best", "outtmpl": str(temp / "%(id)s.%(ext)s"),
            "writethumbnail": True, "overwrites": False,
            "progress_hooks": [_progress_hook(callback, cancel)],
            "postprocessors": POSTPROCESSORS, "quiet": True}
```

Definir `POSTPROCESSORS` com `FFmpegExtractAudio/mp3/320`, `FFmpegMetadata/add_metadata=True` e `EmbedThumbnail/already_have_thumbnail=False`.

- [x] 5.3 Implementar processamento temporário e colocação final

```python
def download(self, song, profile, root, on_progress, cancel):
    target = safe_mp3_path(root, song)
    with TemporaryDirectory(dir=root) as temp:
        self._run(song, profile, Path(temp), on_progress, cancel)
        source = next(Path(temp).glob("*.mp3"))
        return Path(shutil.move(source, target))
```

`_run` usa `YoutubeDL.download([song.url])`; falha, cancelamento ou ausência de `.mp3` não chama `History.record` e não deixa arquivo final.

- [x] 5.4 Instalar FFmpeg e criar teste local de bitrate, tags e capa sem rede

Se `command -v ffmpeg` não encontrar o executável, executar `brew install ffmpeg`; esta instalação no Mac foi autorizada pelo usuário em 16 de julho de 2026.

Gerar `tests/fixtures/tone.wav` com um segundo de tom e usar FFmpeg local para converter, depois verificar com Mutagen:

```python
def test_local_mp3_has_bitrate_and_tags(local_mp3):
    audio = MP3(local_mp3, ID3=EasyID3)
    assert round(audio.info.bitrate / 1000) == 320
    assert audio["title"] == ["Faixa de teste"]
    assert audio["artist"] == ["LocalDeck"]
    assert audio["album"] == ["Fixture"]
```

Abrir o mesmo arquivo com `ID3(local_mp3)` e afirmar que existe ao menos um frame `APIC`; o fixture deve passar pelo mesmo conjunto `POSTPROCESSORS` usado por `MediaDownloader`, não por uma rotina de tags exclusiva do teste.

Run: `.venv/bin/python -m pytest tests/integration/test_media_local.py -v`

Expected: PASS após a instalação autorizada do FFmpeg.

- [x] 5.5 Rodar testes de mídia e commitar

Run: `.venv/bin/python -m pytest tests/unit/test_media_options.py tests/integration/test_media_local.py -v`

Expected: unitários PASS; integração PASS quando FFmpeg estiver disponível.

```bash
git add src/localdeck/media.py tests/unit/test_media_options.py tests/integration tests/fixtures
git commit -m "feat: convert downloads to tagged 320 kbps MP3"
```

## Task 6: Fila serial, progresso, repetição e cancelamento

**Files:**
- Create: `src/localdeck/jobs.py`
- Create: `tests/unit/test_jobs.py`

**Interfaces:**
- Produces: `await JobManager.start(songs: list[Song], context: DownloadContext) -> str`.
- Produces: `JobManager.snapshot(job_id) -> JobSnapshot`.
- Produces: `JobManager.cancel(job_id: str) -> None` e `await JobManager.retry_failed(job_id: str) -> str`.
- Produces: `JobManager.events(job_id) -> AsyncIterator[str]` para SSE.
- Define: `DownloadContext(profile: ChromeProfile, root: Path, history: History)`.
- Define: `JobSnapshot(id: str, items: tuple[JobItem, ...], terminal: bool)`.

- [x] 6.1 Escrever teste de isolamento de falha e ordem serial

```python
@pytest.mark.asyncio
async def test_failure_does_not_stop_next_song(fake_downloader, context):
    fake_downloader.fail_on("a")
    job_id = await manager.start([song("a"), song("b")], context)
    snapshot = await manager.wait(job_id)
    assert states(snapshot) == ["failed", "completed"]
```

Run: `.venv/bin/python -m pytest tests/unit/test_jobs.py -v`

Expected: FAIL porque `JobManager` ainda não existe.

- [x] 6.2 Implementar estado e worker de uma faixa por vez

```python
async def _run(self, job):
    for item in job.items:
        if job.cancel.is_set():
            self._cancel_pending(job)
            break
        await self._run_item(job, item)
    await self._finish(job)
```

`_run_item` muda `queued → active → completed/failed/canceled`, executa mídia via `asyncio.to_thread` e registra histórico somente após retorno de `Path`.

- [x] 6.3 Escrever e satisfazer testes de cancelamento e repetição

```python
@pytest.mark.asyncio
async def test_retry_contains_only_failed_items(failed_job):
    retry_id = await manager.retry_failed(failed_job.id)
    retry = manager.snapshot(retry_id)
    assert [item.song.id for item in retry.items] == ["failed-id"]
```

Run: `.venv/bin/python -m pytest tests/unit/test_jobs.py -v`

Expected: PASS para cancelamento ativo, pendentes cancelados, concluídos preservados e retry seletivo.

- [x] 6.4 Implementar stream SSE com snapshot inicial e heartbeats

```python
async def events(self, job_id):
    queue = self._subscribe(job_id)
    yield encode_sse(self.snapshot(job_id))
    while not self.snapshot(job_id).terminal:
        event = await asyncio.wait_for(queue.get(), timeout=15)
        yield encode_sse(event)
```

No timeout, emitir comentário SSE `: heartbeat\n\n`; remover subscriber em `finally` para evitar vazamento.

- [x] 6.5 Rodar testes da fila e commitar

Run: `.venv/bin/python -m pytest tests/unit/test_jobs.py -v`

Expected: PASS sem tarefas assíncronas pendentes ao terminar.

```bash
git add src/localdeck/jobs.py tests/unit/test_jobs.py
git commit -m "feat: add observable serial download queue"
```

## Task 7: Segurança local, serviços e API FastAPI

**Files:**
- Create: `src/localdeck/security.py`
- Create: `src/localdeck/services.py`
- Create: `src/localdeck/api.py`
- Create: `src/localdeck/app.py`
- Create: `tests/integration/test_api.py`
- Create: `tests/integration/test_security.py`

**Interfaces:**
- Produces: `Services` dataclass com `profiles`, `library`, `destinations`, `jobs` e `prerequisites`.
- Produces: `RuntimeState(profile: ChromeProfile | None, songs: list[Song])`, atualizado apenas após listagem bem-sucedida.
- Produces: `Services.context(root: Path) -> DownloadContext`, usando o perfil ativo de `RuntimeState`.
- Produces: `create_app(services: Services | None = None) -> FastAPI`.
- HTTP: `GET /api/status`, `GET /api/profiles`, `POST /api/library/load`, `POST /api/destinations/choose`.
- HTTP: `POST /api/jobs/manual`, `POST /api/jobs/incremental/preview`, `POST /api/jobs/incremental`, `POST /api/jobs/{id}/cancel`, `POST /api/jobs/{id}/retry`, `GET /api/jobs/{id}/events`.

- [x] 7.1 Escrever testes de loopback, origem, token e destino opaco

```python
def test_mutation_requires_session_token(client):
    response = client.post("/api/destinations/choose", headers={"Origin": LOCAL_ORIGIN})
    assert response.status_code == 403

def test_destination_request_has_no_path_field(client, auth_headers):
    response = client.post("/api/destinations/choose", headers=auth_headers)
    assert set(response.json()) == {"id", "name"}
```

Run: `.venv/bin/python -m pytest tests/integration/test_security.py -v`

Expected: FAIL porque a aplicação ainda não existe.

- [x] 7.2 Implementar guarda de sessão e origem

```python
def validate_mutation(request, token):
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin", "")
    supplied = request.headers.get("x-localdeck-token", "")
    if origin not in LOCAL_ORIGINS or not compare_digest(supplied, token):
        raise HTTPException(403, "ação local não autorizada")
```

Gerar token com `secrets.token_urlsafe(32)` por processo; injetá-lo no `<meta name="localdeck-token">` ao servir `/`; não habilitar CORS.

- [x] 7.3 Escrever testes dos contratos HTTP com serviços falsos

```python
def test_incremental_preview_does_not_start_job(client, auth_headers):
    response = client.post("/api/jobs/incremental/preview", headers=auth_headers)
    assert response.json() == {"count": 2, "ids": ["b", "c"]}
    assert client.app.state.services.jobs.started == []
```

Run: `.venv/bin/python -m pytest tests/integration/test_api.py -v`

Expected: FAIL até as rotas existirem.

- [x] 7.4 Implementar rotas finas e composição de serviços

```python
@router.post("/api/jobs/manual")
async def start_manual(body: ManualRequest, services=Depends(get_services)):
    root = services.destinations.resolve(body.destination_id)
    songs = manual_candidates(set(body.ids), services.songs, History(root).completed())
    return {"job_id": await services.jobs.start(songs, services.context(root))}
```

Cada handler terá no máximo 7 linhas e delegará regras para serviços existentes. Erros de domínio receberão código estável (`session_expired`, `provider_auth_changed`, `disk_full`, `track_unavailable`) e texto acionável em português.

- [x] 7.5 Rodar testes de API/segurança e commitar

Run: `.venv/bin/python -m pytest tests/integration/test_api.py tests/integration/test_security.py -v`

Expected: PASS, incluindo ausência de CORS, origem externa, token errado, path traversal e preview sem efeito colateral.

```bash
git add src/localdeck/security.py src/localdeck/services.py src/localdeck/api.py src/localdeck/app.py tests/integration
git commit -m "feat: expose protected loopback API"
```

## Task 8: Interface LocalDeck catálogo-primeiro

**Files:**
- Create: `src/localdeck/static/index.html`
- Create: `src/localdeck/static/css/tokens.css`
- Create: `src/localdeck/static/css/base.css`
- Create: `src/localdeck/static/css/layout.css`
- Create: `src/localdeck/static/css/components.css`
- Create: `src/localdeck/static/js/api.js`
- Create: `src/localdeck/static/js/store.js`
- Create: `src/localdeck/static/js/render.js`
- Create: `src/localdeck/static/js/app.js`
- Create: `src/localdeck/static/fonts/*`
- Create: `scripts/fetch_fonts.py`
- Create: `tests/e2e/conftest.py`
- Create: `tests/e2e/test_library_flow.py`

**Interfaces:**
- Consumes: os endpoints e eventos definidos na tarefa 7.
- Produces: ações visíveis `Baixar selecionadas`, `Sincronizar novas`, `Cancelar` e `Repetir falhas`.

- [x] 8.1 Adicionar fontes locais e suas licenças

Criar `scripts/fetch_fonts.py` com URLs oficiais e destinos exatos:

```python
ASSETS = {
    "BricolageGrotesque-Variable.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/bricolagegrotesque/BricolageGrotesque%5Bopsz%2Cwdth%2Cwght%5D.ttf",
    "InstrumentSans-Variable.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentsans/InstrumentSans%5Bwdth%2Cwght%5D.ttf",
    "IBMPlexMono-Regular.woff2": "https://raw.githubusercontent.com/IBM/plex/master/packages/plex-mono/fonts/complete/woff2/IBMPlexMono-Regular.woff2",
    "OFL-Bricolage.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/bricolagegrotesque/OFL.txt",
    "OFL-Instrument.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentsans/OFL.txt",
    "OFL-IBMPlex.txt": "https://raw.githubusercontent.com/IBM/plex/master/LICENSE.txt",
}

def download_all(target):
    target.mkdir(parents=True, exist_ok=True)
    for name, url in ASSETS.items():
        urlretrieve(url, target / name)
```

Executar `.venv/bin/python scripts/fetch_fonts.py` e confirmar estes arquivos:

```text
src/localdeck/static/fonts/BricolageGrotesque-Variable.ttf
src/localdeck/static/fonts/InstrumentSans-Variable.ttf
src/localdeck/static/fonts/IBMPlexMono-Regular.woff2
src/localdeck/static/fonts/OFL-Bricolage.txt
src/localdeck/static/fonts/OFL-Instrument.txt
src/localdeck/static/fonts/OFL-IBMPlex.txt
```

Verificar que CSS referencia somente `/static/fonts/...` e que `rg -n "fonts\.googleapis|fonts\.gstatic" src` não encontra resultados.

- [x] 8.2 Escrever o E2E que falha para carregar e selecionar a biblioteca

```python
def test_user_selects_and_starts_manual_download(page, localdeck_server):
    page.goto(localdeck_server)
    page.get_by_role("button", name="Carregar minhas curtidas").click()
    page.get_by_role("checkbox", name="Selecionar After Dark").check()
    page.get_by_role("button", name="Baixar 1 selecionada").click()
    assert page.get_by_text("After Dark — Mr.Kitty").is_visible()
```

Run: `.venv/bin/python -m pytest tests/e2e/test_library_flow.py -v`

Expected: FAIL porque a interface ainda não existe.

Em `tests/e2e/conftest.py`, criar fixture `page` com `sync_playwright()`, `p.chromium.launch(channel="chrome")` e fechamento em `finally`; criar `localdeck_server` com `create_app(fake_services)` em porta livre e aguardar `/api/status` antes do yield.

- [x] 8.3 Implementar estrutura semântica e tokens exatos

```css
:root {
  --case-silver: #e9edf5; --deck-white: #f9fbff;
  --transfer-blue: #284ef5; --signal-orange: #ff693d;
  --ink-navy: #0b1535; --complete-mint: #a8ffdc;
  --font-display: "Bricolage Grotesque", sans-serif;
  --font-body: "Instrument Sans", sans-serif;
  --font-data: "IBM Plex Mono", monospace;
}
```

`index.html` conterá header, `<aside aria-label="Transfer Deck">`, filtros, tabela/lista, fila com `aria-live="polite"`, diálogo de confirmação incremental e região de resumo. O catálogo será o primeiro destino de skip link.

- [x] 8.4 Implementar store, API e renderização sem HTML inseguro

```javascript
export async function api(path, options = {}) {
  const token = document.querySelector('meta[name="localdeck-token"]').content;
  const headers = {"Content-Type": "application/json", "X-LocalDeck-Token": token};
  const response = await fetch(path, {...options, headers: {...headers, ...options.headers}});
  if (!response.ok) throw await response.json();
  return response.json();
}
```

Criar elementos com `document.createElement` e `textContent`; não inserir metadados de música por `innerHTML`. `store.js` mantém perfil, destino, músicas, seleção, preview e job; `render.js` deriva contagens, rótulos e estados do store.

- [x] 8.5 Implementar fluxo incremental com confirmação explícita

```javascript
async function previewIncremental() {
  const preview = await api("/api/jobs/incremental/preview", post(activeDestination()));
  store.set({preview});
  showSyncDialog(preview.count);
}

async function confirmIncremental() {
  const result = await api("/api/jobs/incremental", post(activeDestination()));
  watchJob(result.job_id);
}
```

O primeiro clique somente abre o diálogo com a quantidade; o segundo inicia. Se `count === 0`, mostrar “Sua pasta já está sincronizada” e não abrir fila.

- [x] 8.6 Rodar fluxo principal e commitar

Run: `.venv/bin/python -m pytest tests/e2e/test_library_flow.py -v`

Expected: PASS para carregar, pesquisar, selecionar, baixar manualmente, visualizar preview e confirmar incremental.

```bash
git add scripts/fetch_fonts.py src/localdeck/static tests/e2e
git commit -m "feat: build catalog-first LocalDeck interface"
```

## Task 9: Responsividade, acessibilidade e estados de falha

**Files:**
- Modify: `src/localdeck/static/css/layout.css`
- Modify: `src/localdeck/static/css/components.css`
- Modify: `src/localdeck/static/js/render.js`
- Create: `tests/e2e/test_accessibility.py`
- Create: `tests/e2e/test_responsive.py`
- Create: `tests/e2e/test_job_controls.py`

**Interfaces:**
- Consumes: `JobSnapshot`, códigos de erro e ações da tarefa 8.
- Produces: layout vertical em desktop, régua horizontal em narrow viewport e controles completos por teclado.

- [x] 9.1 Escrever testes que falham para teclado, contraste estrutural e movimento reduzido

```python
def test_reduced_motion_disables_playhead_transition(page, localdeck_server):
    page.emulate_media(reduced_motion="reduce")
    page.goto(localdeck_server)
    value = page.locator(".transfer-playhead").evaluate("e => getComputedStyle(e).transitionDuration")
    assert value == "0s"
```

Adicionar teste que pressiona `Tab` até `Baixar selecionadas`, confirma foco visível por `outlineWidth != "0px"` e verifica que todos os checkboxes têm nome acessível.

- [x] 9.2 Implementar breakpoint por conteúdo e preferência de movimento

```css
@media (max-width: 760px) {
  .workspace { grid-template-columns: 1fr; }
  .transfer-deck { position: sticky; top: 0; flex-direction: row; }
  .song-table { display: block; }
  .primary-action { position: sticky; bottom: 0; min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
```

- [x] 9.3 Escrever e satisfazer testes de falha, cancelamento e retry

```python
def test_failed_track_can_be_retried(page, server_with_failed_job):
    page.goto(server_with_failed_job)
    page.get_by_role("button", name="Repetir 1 falha").click()
    assert page.get_by_text("1 música na fila").is_visible()
```

Mensagens esperadas: sessão → “Entre novamente no YouTube Music pelo Chrome”; disco → “Libere espaço na pasta escolhida”; indisponível → “Esta faixa não está disponível para download”.

- [x] 9.4 Rodar matriz visual e de interação

Run:

```bash
.venv/bin/python -m pytest tests/e2e/test_accessibility.py -v
.venv/bin/python -m pytest tests/e2e/test_responsive.py -v
.venv/bin/python -m pytest tests/e2e/test_job_controls.py -v
```

Expected: PASS em viewport `1440x900` e `390x844`, sem rolagem horizontal e com todos os controles alcançáveis por teclado.

- [x] 9.5 Fazer crítica visual por screenshots e commitar

Capturar desktop, mobile, fila ativa, erro e resumo em `tests/e2e/screenshots/`; comparar com `design.md` e remover qualquer decoração que não comunique fonte, destino, progresso ou estado.

```bash
git add src/localdeck/static tests/e2e
git commit -m "feat: polish responsive and accessible LocalDeck states"
```

## Task 10: Inicialização macOS, documentação e verificação completa

**Files:**
- Create: `src/localdeck/main.py`
- Create: `start.command`
- Create: `README.md`
- Create: `tests/integration/test_startup.py`
- Create: `tests/real/test_real_smoke.py`

**Interfaces:**
- Produces: `localdeck` e `./start.command` como formas equivalentes de iniciar.
- Produces: servidor Uvicorn fixado em `127.0.0.1` com navegador aberto após startup.

- [x] 10.1 Escrever teste que fixa host e impede inicialização fora da `.venv`

```python
def test_server_config_is_loopback():
    config = server_config()
    assert config.host == "127.0.0.1"
    assert config.port == 8765

def test_runtime_requires_venv(monkeypatch):
    monkeypatch.setattr(sys, "prefix", sys.base_prefix)
    with pytest.raises(IsolatedRuntimeRequired):
        require_venv()
```

Run: `.venv/bin/python -m pytest tests/integration/test_startup.py -v`

Expected: FAIL até `main.py` existir.

- [x] 10.2 Implementar entry point e inicializador clicável

```python
def main():
    require_venv()
    config = server_config()
    Timer(0.8, open_page, args=(config.url,)).start()
    uvicorn.run("localdeck.app:create_app", factory=True, host=config.host, port=config.port)
```

`start.command` deve localizar sua própria pasta, verificar `.venv/bin/python`, imprimir comandos de instalação quando ausente e executar `.venv/bin/python -m localdeck.main`. Marcar como executável com `chmod +x start.command`.

```zsh
#!/bin/zsh
set -euo pipefail
PROJECT_DIR=${0:A:h}
cd "$PROJECT_DIR"
if [[ ! -x .venv/bin/python ]]; then
  print "Crie o ambiente: python3 -m venv .venv && .venv/bin/python -m pip install -e '.[dev]'"
  exit 1
fi
exec .venv/bin/python -m localdeck.main
```

- [x] 10.3 Documentar instalação isolada, Node.js 22+ e FFmpeg neste Mac

README deve conter exatamente o fluxo:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
brew install node
brew install ffmpeg
./start.command
```

Explicar que Chrome precisa estar autenticado, o app só usa loopback, cookies não são copiados, histórico fica em `.localdeck/` dentro do destino e 320 kbps não aumenta a fidelidade da fonte.

- [x] 10.4 Criar smoke test real opt-in de uma única faixa

```python
@pytest.mark.real
def test_real_profile_lists_and_downloads_one_authorized_track(real_services, tmp_path):
    songs = real_services.library.fetch(real_services.profiles[0])
    assert songs
    output = real_services.media.download(songs[0], real_services.profiles[0], tmp_path)
    assert output.suffix == ".mp3"
```

Executar somente após confirmação explícita do usuário: `.venv/bin/python -m pytest -m real tests/real/test_real_smoke.py -v -s`.

- [x] 10.5 Executar verificação final completa

Run:

```bash
.venv/bin/ruff check src tests
.venv/bin/python -m pytest -m "not real" -v
openspec validate build-liked-music-downloader --type change --strict
git diff --check
```

Expected: Ruff sem erros, todos os testes não reais PASS, OpenSpec válido e nenhum erro de whitespace.

- [x] 10.6 Fazer teste manual de aceite e commitar

Aceite manual: abrir `./start.command`, escolher pasta, carregar curtidas, baixar uma seleção autorizada, confirmar tags/capa, executar sincronização e verificar que nenhum arquivo é duplicado ou apagado.

```bash
git add README.md start.command src/localdeck/main.py tests/integration/test_startup.py tests/real
git commit -m "docs: finish LocalDeck setup and acceptance flow"
```
