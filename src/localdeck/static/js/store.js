const state = {
  profiles: [], profile: null, destination: null, songs: [], selection: new Set(), downloaded: new Set(),
  preview: null, job: null, starting: false, reconnecting: false, notice: null, query: "", filter: "all",
  status: null, error: null,
};
const listeners = new Set();

export function getState() {
  return state;
}

export function set(patch) {
  Object.assign(state, patch);
  listeners.forEach((listener) => listener(state));
}

export function subscribe(listener) {
  listeners.add(listener);
  listener(state);
  return () => listeners.delete(listener);
}

export function toggleSong(id, selected) {
  const selection = new Set(state.selection);
  selected ? selection.add(id) : selection.delete(id);
  set({selection});
}

export function selectedSongs() {
  return state.songs.filter((song) => state.selection.has(song.id));
}
