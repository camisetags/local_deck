import {getState} from "./store.js";

const byId = (id) => document.getElementById(id);
const ITEM_STATE = {queued: "Na fila", active: "Baixando", completed: "Concluída", skipped: "Ignorada", failed: "Falhou", canceled: "Cancelada"};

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
  return ["python", "chrome", "ffmpeg"].every((name) => status?.[name] === true);
}

function renderDeck(state) {
  const count = state.selection.size;
  byId("selection-count").textContent = String(count).padStart(2, "0");
  byId("download-selected").textContent = downloadLabel(count);
  byId("download-selected").disabled = count === 0 || !prerequisitesReady(state.status);
  byId("sync-new").disabled = state.songs.length === 0 || !prerequisitesReady(state.status);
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

function queueItem(item) {
  const row = element("li");
  row.append(element("strong", "", itemText(item)));
  row.append(element("span", "", itemState(item)));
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
  return `${completed} · ${failed} · ${canceled}`;
}

function summaryTitle(notice, items) {
  if (notice) return notice;
  if (items.some((item) => item.state === "failed")) return "Transferência concluída com falhas";
  return "Transferência concluída";
}

function summaryState(state) {
  const notice = state.notice;
  const items = jobItems(state.job);
  return {visible: Boolean(notice || state.job?.terminal), title: summaryTitle(notice, items), copy: notice ? "Nenhuma faixa nova para baixar." : totals(items), failures: items.some((item) => item.state === "failed")};
}

function renderSummary(state) {
  const summary = summaryState(state);
  byId("summary").hidden = !summary.visible;
  byId("summary-title").textContent = summary.title;
  byId("summary-copy").textContent = summary.copy;
  byId("retry-failures").hidden = !summary.failures;
}

function renderJob(state) {
  byId("queue").hidden = !state.job;
  byId("queue").classList.toggle("is-terminal", Boolean(state.job?.terminal));
  byId("queue-title").textContent = state.job?.terminal ? "Transferência encerrada" : "Transferência em andamento";
  byId("queue-items").replaceChildren(...jobItems(state.job).map(queueItem));
  renderSummary(state);
}

function statusCopy(status) {
  if (!status) return "Verificando sistema";
  if (!status.python) return "Use Python 3.11 ou mais recente";
  if (!status.chrome) return "Abra o Chrome para acessar suas curtidas";
  if (!status.ffmpeg) return "Instale o FFmpeg para liberar downloads";
  return "Sistema pronto";
}

function renderStatus(state) {
  byId("profile-name").textContent = state.profile?.name || "Perfil do Chrome";
  byId("destination-name").textContent = state.destination?.name || "Nenhuma pasta";
  byId("source-status").textContent = state.songs.length ? "Catálogo pronto" : "Aguardando";
  renderSystem(state.status);
}

function renderSystem(status) {
  byId("system-state").classList.toggle("is-ready", prerequisitesReady(status));
  byId("system-state").lastChild.textContent = statusCopy(status);
}

function renderError(state) {
  byId("error-message").hidden = !state.error;
  byId("error-message").textContent = state.error || "";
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
  renderError(state);
}
