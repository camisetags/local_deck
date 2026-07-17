import {getState} from "./store.js";

const byId = (id) => document.getElementById(id);
const ITEM_STATE = {queued: "Na fila", active: "Baixando", completed: "Concluída", skipped: "Ignorada", failed: "Falhou", canceled: "Cancelada"};
const ERROR_COPY = {
  session_expired: "Sua sessão expirou. Escolha outro perfil ou entre novamente no YouTube Music pelo Chrome.",
  provider_auth_changed: "O acesso mudou. Escolha outro perfil ou entre novamente no YouTube Music pelo Chrome.",
  profile_state_unavailable: "Não foi possível ler os perfis. Abra o Chrome e tente novamente.",
  network_unavailable: "Sem conexão. Verifique sua rede e tente novamente.",
  disk_full: "A pasta escolhida está sem espaço. Libere espaço na pasta escolhida.",
  destination_not_authorized: "Escolha novamente a pasta de destino.",
  track_unavailable: "Esta faixa não está disponível para download.",
};

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function duration(seconds) {
  if (!seconds) return "—";
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function stateLabel(song) {
  if (getState().downloaded.has(song.id)) return "Baixada";
  if (getState().selection.has(song.id)) return "Selecionada";
  return "Disponível";
}

function checkbox(song) {
  const input = element("input");
  Object.assign(input, {type: "checkbox", checked: getState().selection.has(song.id)});
  input.dataset.songId = song.id;
  input.setAttribute("aria-label", `Selecionar ${song.title}`);
  return input;
}

function cell(content) {
  const node = element("td");
  node.append(content instanceof Node ? content : document.createTextNode(content));
  return node;
}

function songRow(song) {
  const row = element("tr");
  row.dataset.songId = song.id;
  [checkbox(song), song.title, song.artist, duration(song.duration_seconds), stateLabel(song)]
    .forEach((content) => row.append(cell(content)));
  return row;
}

function visibleSongs(state) {
  const query = state.query.trim().toLocaleLowerCase("pt-BR");
  const matches = (song) => `${song.title} ${song.artist}`.toLocaleLowerCase("pt-BR").includes(query);
  return songsByFilter(state).filter(matches);
}

function songsByFilter(state) {
  if (state.filter === "selected") return state.songs.filter((song) => state.selection.has(song.id));
  if (state.filter === "downloaded") return state.songs.filter((song) => state.downloaded.has(song.id));
  return state.songs;
}

function renderCatalog(state) {
  byId("empty-state").hidden = state.songs.length > 0;
  byId("track-table").hidden = state.songs.length === 0;
  byId("songs").replaceChildren(...visibleSongs(state).map(songRow));
  byId("catalog-count").textContent = `${String(state.songs.length).padStart(2, "0")} faixas`;
}

function downloadLabel(count) {
  return count === 1 ? "Baixar 1 selecionada" : `Baixar ${count} selecionadas`;
}

function prerequisitesReady(status) {
  return ["python", "chrome", "ffmpeg", "node"].every((name) => status?.[name] === true);
}

function jobBusy(state) {
  return state.starting || Boolean(state.job && !state.job.terminal);
}

function renderDeck(state) {
  const count = state.selection.size;
  byId("selection-count").textContent = String(count).padStart(2, "0");
  renderStartActions(state, count);
}

function renderStartActions(state, count) {
  const ready = prerequisitesReady(state.status);
  const busy = jobBusy(state);
  byId("download-selected").textContent = downloadLabel(count);
  byId("load-library").disabled = busy || !ready || !state.profile;
  byId("choose-destination").disabled = busy || !ready;
  byId("download-selected").disabled = busy || count === 0 || !ready;
  byId("sync-new").disabled = busy || state.songs.length === 0 || !ready;
}

function itemText(item) {
  const song = item.song || item;
  return `${song.title} — ${song.artist}`;
}

function itemState(item) {
  const percent = item.progress?.percent;
  if (item.state === "active" && Number.isFinite(percent)) return `Baixando · ${Math.round(percent)}%`;
  return ITEM_STATE[item.state] || "Na fila";
}

function errorCopy(error) {
  return ERROR_COPY[error?.code] || "Não foi possível concluir a ação. Tente novamente.";
}

function queueMeta(item) {
  const meta = element("div", "queue__meta");
  meta.append(element("span", "", itemState(item)));
  if (item.state === "failed") meta.append(element("small", "", errorCopy(item.error)));
  return meta;
}

function queueItem(item) {
  const row = element("li");
  row.append(element("strong", "", itemText(item)));
  row.append(queueMeta(item));
  return row;
}

function jobItems(job) {
  return job?.items || [];
}

function total(items, state, singular, plural) {
  const count = items.filter((item) => item.state === state).length;
  return `${count} ${count === 1 ? singular : plural}`;
}

function totals(items) {
  const completed = total(items, "completed", "concluída", "concluídas");
  const failed = total(items, "failed", "falha", "falhas");
  const canceled = total(items, "canceled", "cancelada", "canceladas");
  const skipped = total(items, "skipped", "ignorada", "ignoradas");
  return `${completed} · ${failed} · ${canceled} · ${skipped}`;
}

function summaryTitle(notice, items) {
  if (notice) return notice;
  if (items.some((item) => item.state === "failed")) return "Transferência concluída com falhas";
  return "Transferência concluída";
}

function summaryState(state) {
  const notice = state.notice;
  const items = jobItems(state.job);
  const failures = items.filter((item) => item.state === "failed").length;
  return {visible: Boolean(notice || state.job?.terminal), title: summaryTitle(notice, items), copy: notice ? "Nenhuma faixa nova para baixar." : totals(items), failures};
}

function renderSummary(state) {
  const summary = summaryState(state);
  byId("summary").hidden = !summary.visible;
  byId("summary-title").textContent = summary.title;
  byId("summary-copy").textContent = summary.copy;
  renderRetry(summary.failures, state.starting);
}

function renderRetry(count, starting) {
  byId("retry-failures").hidden = count === 0;
  byId("retry-failures").disabled = starting;
  byId("retry-failures").textContent = `Repetir ${count} ${count === 1 ? "falha" : "falhas"}`;
}

function queueTitle(job) {
  if (job?.cancelRequested) return "Cancelamento solicitado";
  if (job?.terminal) return "Transferência encerrada";
  const queued = jobItems(job).filter((item) => item.state === "queued").length;
  return queued ? `${queued} ${queued === 1 ? "música" : "músicas"} na fila` : "Transferência em andamento";
}

function renderQueueFrame(job, reconnecting) {
  byId("queue").hidden = !job;
  byId("queue").classList.toggle("is-terminal", Boolean(job?.terminal));
  byId("queue-title").textContent = queueTitle(job);
  byId("cancel-job").disabled = Boolean(job?.cancelRequested);
  byId("stream-status").hidden = !reconnecting;
}

function renderJob(state) {
  renderQueueFrame(state.job, state.reconnecting);
  byId("queue-items").replaceChildren(...jobItems(state.job).map(queueItem));
  renderSummary(state);
}

function statusCopy(status) {
  if (!status) return "Verificando sistema";
  if (!status.python) return "Use Python 3.11 ou mais recente";
  if (!status.chrome) return "Abra o Chrome para acessar suas curtidas";
  if (!status.ffmpeg) return "Instale o FFmpeg para liberar downloads";
  if (!status.node) return "Instale o Node.js 22 ou mais recente";
  return "Sistema pronto";
}

function renderStatus(state) {
  byId("destination-name").textContent = state.destination?.name || "Nenhuma pasta";
  byId("source-status").textContent = state.status?.library_loaded ? "Catálogo pronto" : "Aguardando";
  renderSystem(state.status);
}

function profileOption(profile) {
  const option = element("option", "", profile.name);
  option.value = profile.key;
  return option;
}

function renderProfiles(state) {
  const select = byId("profile-select");
  select.replaceChildren(...state.profiles.map(profileOption));
  select.value = state.profile?.key || "";
  select.disabled = state.profiles.length === 0 || jobBusy(state);
}

function renderSystem(status) {
  byId("system-state").classList.toggle("is-ready", prerequisitesReady(status));
  byId("system-state").lastChild.textContent = statusCopy(status);
}

function renderError(state) {
  byId("error-message").hidden = !state.error;
  byId("error-message").textContent = state.error ? errorCopy(state.error) : "";
}

export function render() {
  const state = getState();
  renderCatalog(state);
  renderDeck(state);
  renderJob(state);
  renderPeripheral(state);
}

function renderPeripheral(state) {
  renderStatus(state);
  renderProfiles(state);
  renderError(state);
}
