import {getState} from "./store.js";

const byId = (id) => document.getElementById(id);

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
  if (song.downloaded) return "Baixada";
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
  if (state.filter === "downloaded") return state.songs.filter((song) => song.downloaded);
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

function renderDeck(state) {
  const count = state.selection.size;
  byId("selection-count").textContent = String(count).padStart(2, "0");
  byId("download-selected").textContent = downloadLabel(count);
  byId("download-selected").disabled = count === 0;
  byId("sync-new").disabled = state.songs.length === 0;
}

function itemText(item) {
  const song = item.song || item;
  return `${song.title} — ${song.artist}`;
}

function queueItem(item) {
  const row = element("li");
  row.append(element("strong", "", itemText(item)));
  row.append(element("span", "", item.state || "na fila"));
  return row;
}

function jobItems(job) {
  return job?.items || [];
}

function totals(items) {
  const count = (name) => items.filter((item) => item.state === name).length;
  return `${count("completed")} concluídas · ${count("failed")} falhas · ${count("canceled")} canceladas`;
}

function summaryState(state) {
  const notice = state.notice;
  const items = jobItems(state.job);
  return {visible: Boolean(notice || state.job?.terminal), title: notice || "Transferência concluída", copy: notice ? "Nenhuma faixa nova para baixar." : totals(items), failures: items.some((item) => item.state === "failed")};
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
  byId("queue-items").replaceChildren(...jobItems(state.job).map(queueItem));
  renderSummary(state);
}

function renderStatus(state) {
  byId("profile-name").textContent = state.profile?.name || "Perfil do Chrome";
  byId("destination-name").textContent = state.destination?.name || "Nenhuma pasta";
  byId("source-status").textContent = state.songs.length ? "Catálogo pronto" : "Aguardando";
  byId("system-state").classList.toggle("is-ready", Boolean(state.status));
  byId("system-state").lastChild.textContent = state.status ? "Sistema pronto" : "Verificando sistema";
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
