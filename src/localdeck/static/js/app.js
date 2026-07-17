import {api, jobEvents, post} from "./api.js";
import {getState, selectedSongs, set, subscribe, toggleSong} from "./store.js";
import {render} from "./render.js";

const byId = (id) => document.getElementById(id);

function message(error) {
  if (error?.error?.code) return error.error;
  return {code: "unknown", message: "A ação não foi concluída."};
}

async function run(action) {
  set({error: null});
  try { return await action();
  } catch (error) {
    set({error: message(error)});
  }
}

function songsFrom(payload) {
  return Array.isArray(payload) ? payload : payload.songs || [];
}

function profilesFrom(payload) {
  return Array.isArray(payload) ? payload : payload.profiles || [];
}

async function bootstrap() {
  await Promise.all([bootstrapStatus(), bootstrapProfiles()]);
}

async function bootstrapStatus() {
  try { set({status: await api("/api/status")});
  } catch (error) { set({error: message(error)}); }
}

async function bootstrapProfiles() {
  try {
    const profiles = profilesFrom(await api("/api/profiles"));
    set({profiles, profile: profiles[0] || null});
  } catch (error) { set({profiles: [], profile: null, error: message(error)}); }
}

async function loadLibrary() {
  const profile_key = getState().profile?.key;
  const payload = await api("/api/library/load", post({profile_key}));
  set({songs: songsFrom(payload), selection: new Set()});
  if (getState().destination) await refreshPreview(await activeDestination());
}

function selectProfile(event) {
  const profile = getState().profiles.find((item) => item.key === event.target.value) || null;
  set({profile, songs: [], selection: new Set(), downloaded: new Set(), preview: null, error: null});
}

async function chooseDestination() {
  const destination = await api("/api/destinations/choose", post());
  if (!destination) return null;
  set({destination});
  await refreshPreview({destination_id: destination.id});
  return destination;
}

async function activeDestination() {
  const destination = getState().destination || await chooseDestination();
  return {destination_id: destination.id};
}

function queued(jobId, items) {
  return {id: jobId, items: items.map((song) => ({song, state: "queued"})), terminal: false};
}

function streamFailure(stream) {
  stream.close();
}

function receiveJob(job) {
  const previous = getState().job;
  const requested = getState().job?.cancelRequested && !job.terminal;
  set({job: requested ? {...job, cancelRequested: true} : job});
  if (job.terminal && !previous?.terminal) void run(refreshActivePreview);
}

function watchJob(jobId, items) {
  set({job: queued(jobId, items), notice: null, preview: null});
  return jobEvents(jobId, receiveJob, streamFailure);
}

function jobBusy() {
  const {job, starting} = getState();
  return starting || Boolean(job && !job.terminal);
}

async function startOnce(action) {
  if (jobBusy()) return;
  set({starting: true});
  try { await action();
  } finally { set({starting: false}); }
}

async function createManualJob() {
  const items = selectedSongs();
  const destination = await activeDestination();
  const result = await api("/api/jobs/manual", post({...destination, ids: items.map((item) => item.id)}));
  watchJob(result.job_id, items);
}

async function startManual() {
  return startOnce(createManualJob);
}

function previewSongs(preview) {
  return getState().songs.filter((song) => preview.ids.includes(song.id));
}

async function refreshPreview(destination) {
  const preview = await api("/api/jobs/incremental/preview", post(destination));
  const pending = new Set(preview.ids);
  const downloaded = new Set(getState().songs.filter((song) => !pending.has(song.id)).map((song) => song.id));
  set({preview, downloaded});
  return preview;
}

async function refreshActivePreview() {
  await refreshPreview(await activeDestination());
}

function syncCopy(count) {
  if (count === 1) return {message: "1 nova faixa está pronta para baixar.", action: "Confirmar 1 download"};
  return {message: `${count} novas faixas estão prontas para baixar.`, action: `Confirmar ${count} downloads`};
}

function applySyncCopy(count) {
  const copy = syncCopy(count);
  byId("sync-count").textContent = copy.message;
  byId("confirm-sync").textContent = copy.action;
}

function showSyncDialog(count) {
  if (count === 0) return set({job: null, notice: "Sua pasta já está sincronizada"});
  set({notice: null});
  applySyncCopy(count);
  byId("sync-dialog").showModal();
}

async function previewIncremental() {
  if (jobBusy()) return;
  const destination = await activeDestination();
  const preview = getState().preview || await refreshPreview(destination);
  showSyncDialog(preview.count);
}

async function confirmIncremental(event) {
  event.preventDefault();
  byId("sync-dialog").close();
  return startOnce(startIncremental);
}

async function startIncremental() {
  const body = {...await activeDestination(), confirmed: true};
  const result = await api("/api/jobs/incremental", post(body));
  if (!result.job_id) return finishEmptyIncremental();
  watchJob(result.job_id, previewSongs(getState().preview));
}

async function finishEmptyIncremental() {
  await refreshActivePreview();
  showSyncDialog(0);
}

function cancelState(job, requested) {
  return job && !job.terminal ? {...job, cancelRequested: requested} : job;
}

function rollbackCancel(id) {
  const current = getState().job;
  if (current?.id === id && !current.terminal) set({job: cancelState(current, false)});
}

async function cancelJob() {
  const job = getState().job;
  if (!job || job.cancelRequested || job.terminal) return;
  set({job: cancelState(job, true)});
  try { await api(`/api/jobs/${job.id}/cancel`, post());
  } catch (error) { rollbackCancel(job.id); throw error; }
}

async function retryFailures() {
  return startOnce(retryFailedJob);
}

async function retryFailedJob() {
  const id = getState().job?.id;
  const items = jobFailures();
  const result = await api(`/api/jobs/${id}/retry`, post());
  watchJob(result.job_id, items);
}

function jobFailures() {
  return getState().job.items.filter((item) => item.state === "failed").map((item) => item.song);
}

function bindButtons() {
  byId("load-library").addEventListener("click", () => run(loadLibrary));
  byId("choose-destination").addEventListener("click", () => run(chooseDestination));
  byId("download-selected").addEventListener("click", () => run(startManual));
  byId("sync-new").addEventListener("click", () => run(previewIncremental));
}

function bindJobButtons() {
  byId("confirm-sync").addEventListener("click", (event) => run(() => confirmIncremental(event)));
  byId("cancel-job").addEventListener("click", () => run(cancelJob));
  byId("retry-failures").addEventListener("click", () => run(retryFailures));
}

function bindFilters() {
  byId("search").addEventListener("input", (event) => set({query: event.target.value}));
  byId("state-filter").addEventListener("change", (event) => set({filter: event.target.value}));
}

function bindProfile() {
  byId("profile-select").addEventListener("change", selectProfile);
}

function bindSelection() {
  byId("songs").addEventListener("change", (event) => {
    if (event.target.matches("[data-song-id]")) toggleSong(event.target.dataset.songId, event.target.checked);
  });
}

function bindControls() {
  bindJobButtons();
  bindFilters();
  bindProfile();
  bindSelection();
}

function start() {
  subscribe(render);
  bindButtons();
  bindControls();
  run(bootstrap);
}

start();
