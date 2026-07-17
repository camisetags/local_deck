import {api, jobEvents, post} from "./api.js";
import {getState, selectedSongs, set, subscribe, toggleSong} from "./store.js";
import {render} from "./render.js";

const byId = (id) => document.getElementById(id);
let libraryGeneration = 0;
let previewRequestId = 0;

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

function libraryStatus(library_loaded) {
  return {...(getState().status || {}), library_loaded};
}

function resetLibrary(patch = {}) {
  set({songs: [], selection: new Set(), downloaded: new Set(), preview: null, status: libraryStatus(false), ...patch});
}

function authError(error) {
  return ["session_expired", "provider_auth_changed"].includes(error?.error?.code);
}

function nextLibraryGeneration() {
  libraryGeneration += 1;
  nextPreviewRequestId();
  return libraryGeneration;
}

function activeLibraryGeneration(generation) {
  return generation === libraryGeneration;
}

function nextPreviewRequestId() {
  previewRequestId += 1;
  return previewRequestId;
}

function activePreviewRequest(generation, requestId) {
  return activeLibraryGeneration(generation) && requestId === previewRequestId;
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
  const generation = nextLibraryGeneration();
  const payload = await fetchLibrary(getState().profile?.key, generation);
  if (!payload || !activeLibraryGeneration(generation)) return;
  set({songs: songsFrom(payload), selection: new Set(), status: libraryStatus(true)});
  await previewLoadedLibrary(generation);
}

async function fetchLibrary(profile_key, generation) {
  try { return await api("/api/library/load", post({profile_key}));
  } catch (error) { return handleLibraryError(error, generation); }
}

function handleLibraryError(error, generation) {
  if (!activeLibraryGeneration(generation)) return null;
  if (authError(error)) resetLibrary();
  throw error;
}

async function previewLoadedLibrary(generation) {
  const destination = getState().destination;
  if (destination) await refreshPreview({destination_id: destination.id}, generation);
}

function selectProfile(event) {
  const profile = getState().profiles.find((item) => item.key === event.target.value) || null;
  nextLibraryGeneration();
  resetLibrary({profile, error: null});
}

async function chooseDestination() {
  const destination = await api("/api/destinations/choose", post());
  if (!destination) return null;
  applyDestination(destination);
  if (getState().status?.library_loaded) await refreshPreview({destination_id: destination.id});
  return destination;
}

function applyDestination(destination) {
  nextPreviewRequestId();
  set({destination, preview: null, downloaded: new Set()});
}

async function activeDestination() {
  const destination = getState().destination || await chooseDestination();
  return destination ? {destination_id: destination.id} : null;
}

function queued(jobId, items) {
  return {id: jobId, items: items.map((song) => ({song, state: "queued"})), terminal: false};
}

function streamFailure() {
  set({reconnecting: true});
}

function receiveJob(job, stream) {
  const previous = getState().job;
  const requested = getState().job?.cancelRequested && !job.terminal;
  set({job: requested ? {...job, cancelRequested: true} : job, reconnecting: false});
  if (job.terminal) stream.close();
  if (job.terminal && !previous?.terminal) void run(refreshActivePreview);
}

function watchJob(jobId, items) {
  set({job: queued(jobId, items), notice: null, preview: null, reconnecting: false});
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
  if (!destination) return;
  return startManualJob(destination, items);
}

async function startManualJob(destination, items) {
  const result = await api("/api/jobs/manual", post({...destination, ids: items.map((item) => item.id)}));
  if (!result.job_id) return finishEmptyManual();
  watchJob(result.job_id, items);
}

async function finishEmptyManual() {
  await refreshActivePreview();
  set({job: null, notice: "As faixas selecionadas já estão baixadas"});
}

async function startManual() {
  return startOnce(createManualJob);
}

function previewSongs(preview) {
  return getState().songs.filter((song) => preview.ids.includes(song.id));
}

async function refreshPreview(destination, generation = libraryGeneration) {
  const requestId = nextPreviewRequestId();
  const preview = await fetchPreview(destination, generation, requestId);
  if (!preview || !activePreviewRequest(generation, requestId)) return null;
  applyPreview(preview);
  return preview;
}

async function fetchPreview(destination, generation, requestId) {
  try { return await api("/api/jobs/incremental/preview", post(destination));
  } catch (error) { return handlePreviewError(error, generation, requestId); }
}

function handlePreviewError(error, generation, requestId) {
  if (!activePreviewRequest(generation, requestId)) return null;
  throw error;
}

function applyPreview(preview) {
  const pending = new Set(preview.ids);
  const downloaded = new Set(getState().songs.filter((song) => !pending.has(song.id)).map((song) => song.id));
  set({preview, downloaded});
}

async function refreshActivePreview() {
  const destination = await activeDestination();
  if (destination) await refreshPreview(destination);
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
  if (!destination) return;
  const preview = getState().preview || await refreshPreview(destination);
  if (preview) showSyncDialog(preview.count);
}

async function confirmIncremental(event) {
  event.preventDefault();
  byId("sync-dialog").close();
  return startOnce(startIncremental);
}

async function startIncremental() {
  const destination = await activeDestination();
  if (!destination) return;
  const result = await requestIncremental(destination);
  if (!result.job_id) return finishEmptyIncremental();
  watchJob(result.job_id, previewSongs(getState().preview));
}

async function requestIncremental(destination) {
  return api("/api/jobs/incremental", post({...destination, confirmed: true}));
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
