/* Live Server uses port 5500 locally. FastAPI serves the dashboard at its own origin. */
const GG_CONFIG = {
  apiBase: location.port === "5500" || location.protocol === "file:" ? "http://127.0.0.1:8000" : "",
  apiPath: "/api/v1"
};
