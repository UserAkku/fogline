/* The deployed API base. The front end has no build step, so this file is the
   only place the API URL lives: the repo runs as-is, and a local server can
   override it (apiBase: "" means "same origin"). */
window.FOGLINE_CONFIG = window.FOGLINE_CONFIG || { apiBase: "https://i8e3edofg8.execute-api.ap-south-1.amazonaws.com/prod" };
