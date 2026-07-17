export async function api(path, options = {}) {
  const token = document.querySelector('meta[name="localdeck-token"]').content;
  const headers = {"Content-Type": "application/json", "X-LocalDeck-Token": token};
  const response = await fetch(path, {...options, headers: {...headers, ...options.headers}});
  if (!response.ok) throw await response.json();
  return response.json();
}

export function post(body = {}) {
  return {method: "POST", body: JSON.stringify(body)};
}

export function jobEvents(jobId, receive, fail) {
  const stream = new EventSource(`/api/jobs/${jobId}/events`);
  stream.onmessage = (event) => receive(JSON.parse(event.data));
  stream.onerror = () => fail(stream);
  return stream;
}
